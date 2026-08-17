# -*- coding: utf-8 -*-
"""IndexNow URL 自动提交 —— 让发布到 cnblogs 的文章 24h 内进入 Bing 索引
（进而被 ChatGPT / Copilot / Kimi 等搜索引擎检索到）。

公开接口
--------
- submit_url(url, host=None, key=None, key_location=None) -> dict
    单次提交；返回 ``{"ok": bool, "status_code": int|None, "body": str, ...}``。
- enqueue_failed_url(url, last_error="") -> None
    把失败的 URL 落到 ``data/pending_index_queue.json``，下次启动重试。
- submit_pending_queue() -> dict
    扫描重试队列再次提交；重试 >= 3 次的丢弃。

CLI
---
``python -m core.index_submit --test "https://cnblogs.com/svccs/p/21783342"``
``python -m core.index_submit``                （不带参数则跑重试队列一次）
"""
import os
import json
import time
import argparse
import logging
from pathlib import Path
from typing import Dict, List
from urllib import request as urlrequest
from urllib.error import HTTPError, URLError

from config.settings import DATA_DIR, INDEXNOW_HOST, INDEXNOW_KEY

logger = logging.getLogger("index_submit")

INDEXNOW_ENDPOINT = "https://api.indexnow.org/indexnow"
PENDING_QUEUE_PATH = DATA_DIR / "pending_index_queue.json"
MAX_RETRIES = 3
REQUEST_TIMEOUT = 15  # 秒


def _read_queue() -> List[Dict]:
    """读取重试队列；不存在或损坏时返回空列表，绝不抛出。"""
    if not PENDING_QUEUE_PATH.exists():
        return []
    try:
        with open(PENDING_QUEUE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception as e:
        logger.warning("读取 IndexNow 重试队列失败（按空队列处理）: %s", e)
        return []


def _write_queue(items: List[Dict]) -> None:
    PENDING_QUEUE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(PENDING_QUEUE_PATH, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)


def enqueue_failed_url(url: str, last_error: str = "") -> None:
    """提交失败时调用；同一 URL 在队列中只占一条，重试次数累加。"""
    items = _read_queue()
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    for item in items:
        if item.get("url") == url:
            item["retries"] = int(item.get("retries", 0)) + 1
            item["last_error"] = last_error
            item["last_attempt_at"] = now
            _write_queue(items)
            return
    items.append({
        "url": url,
        "retries": 1,
        "last_error": last_error,
        "first_attempt_at": now,
        "last_attempt_at": now,
    })
    _write_queue(items)


def submit_url(url: str, host: str = None, key: str = None,
               key_location: str = None) -> Dict:
    """提交单个 URL 到 IndexNow；任何异常都不向上抛，返回 dict。

    Parameters
    ----------
    url : str
        要提交的 URL（必须包含 scheme）。
    host / key / key_location : str, optional
        覆盖默认配置（默认从 .env 读 INDEXNOW_HOST / INDEXNOW_KEY）。

    Returns
    -------
    dict
        ``ok`` 表示 2xx，``status_code`` 为 HTTP 码，``body`` 为响应体（可能为空），
        ``error`` 在网络异常时填入（HTTP 错误时通常在 body）。
    """
    host = (host or INDEXNOW_HOST or "").strip()
    key = (key or INDEXNOW_KEY or "").strip()
    key_location = (key_location or f"https://{host}/{key}.txt").strip()

    payload = {
        "host": host,
        "key": key,
        "keyLocation": key_location,
        "urlList": [url],
    }
    body = json.dumps(payload).encode("utf-8")
    req = urlrequest.Request(
        INDEXNOW_ENDPOINT,
        data=body,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urlrequest.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
            status_code = resp.status
            resp_body = resp.read().decode("utf-8", errors="ignore")
        ok = 200 <= status_code < 300
        return {"ok": ok, "status_code": status_code, "body": resp_body, "url": url}
    except HTTPError as e:
        body_text = ""
        try:
            body_text = e.read().decode("utf-8", errors="ignore")
        except Exception:
            pass
        return {
            "ok": False, "status_code": e.code, "body": body_text,
            "url": url, "error": str(e),
        }
    except (URLError, TimeoutError, OSError) as e:
        return {
            "ok": False, "status_code": None, "body": "",
            "url": url, "error": str(e),
        }
    except Exception as e:
        return {
            "ok": False, "status_code": None, "body": "",
            "url": url, "error": f"{type(e).__name__}: {e}",
        }


def submit_pending_queue() -> Dict:
    """把 data/pending_index_queue.json 里所有 URL 再提交一遍。

    - 成功：从队列删除（已不需要再重试）。
    - 失败且重试 < MAX_RETRIES：保留并累加重试次数。
    - 失败且重试 >= MAX_RETRIES：从队列删除（丢弃）。
    """
    items = _read_queue()
    if not items:
        return {"total": 0, "succeeded": 0, "failed": 0, "dropped": 0}

    succeeded = failed = dropped = 0
    kept: List[Dict] = []
    for item in items:
        url = item.get("url", "")
        if not url:
            continue
        result = submit_url(url)
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        if result.get("ok"):
            succeeded += 1
            continue
        retries = int(item.get("retries", 0)) + 1
        item["retries"] = retries
        item["last_error"] = (
            f"{result.get('status_code')} {result.get('error','')}"
        ).strip()
        item["last_attempt_at"] = now
        if retries >= MAX_RETRIES:
            dropped += 1
            # 不放回 kept，丢弃
        else:
            failed += 1
            kept.append(item)
    _write_queue(kept)
    summary = {"total": len(items), "succeeded": succeeded,
               "failed": failed, "dropped": dropped}
    logger.info("IndexNow 重试队列扫描完成: %s", summary)
    return summary


def _cli() -> None:
    parser = argparse.ArgumentParser(
        description="IndexNow URL submission tester / 重试队列扫描器",
    )
    parser.add_argument(
        "--test", metavar="URL",
        help="提交单个 URL（用于冒烟测试），省略则扫描重试队列",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s")
    if args.test:
        result = submit_url(args.test)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        result = submit_pending_queue()
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    _cli()
