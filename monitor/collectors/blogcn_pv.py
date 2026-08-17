"""博客园 PV / 评论数采集器（同步 Playwright，写入 data/cnblogs_pv.json）。

不继承 BaseCollector——这不是 search 型的 collector，而是一次独立 scrape 任务。
调度器每天 03:05 跑一次 collect_pv_for_client(client_id)。
"""

import asyncio
import json
import logging
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
PV_JSON_PATH = DATA_DIR / "cnblogs_pv.json"
ERROR_LOG_PATH = DATA_DIR / "collect_errors.log"

CNBLOGS_USER_HOME = "https://www.cnblogs.com/svccs/"
CNBLOBS_PAGINATION = "https://www.cnblogs.com/svccs/default.html?page={page}"

# 默认用户名为 svccs；如果需要支持其他用户名可以从 publish_records.json 解析
DEFAULT_USERNAME = "svccs"


def _load_existing_pv_state() -> Dict:
    if PV_JSON_PATH.exists():
        try:
            with open(str(PV_JSON_PATH), "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"[blogcn_pv] failed to load existing state: {e}")
    return {"last_run_at": "", "clients": {}}


def _save_pv_state(state: Dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = PV_JSON_PATH.with_suffix(".json.tmp")
    with open(str(tmp), "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    tmp.replace(PV_JSON_PATH)


def _log_error(client_id: str, message: str) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    line = f"{datetime.now().isoformat()}\t{client_id}\t{message}\n"
    try:
        with open(str(ERROR_LOG_PATH), "a", encoding="utf-8") as f:
            f.write(line)
    except Exception as e:
        logger.warning(f"[blogcn_pv] failed to write error log: {e}")


def _scrape_user_homepage(username: str, max_pages: int = 5) -> List[Dict]:
    """同步抓取博客园用户主页的所有文章列表。

    返回 [{url, title, pv, comment_count}]。
    """
    from playwright.sync_api import sync_playwright

    results: Dict[str, Dict] = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
        )
        try:
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                ),
                viewport={"width": 1280, "height": 800},
            )
            page = context.new_page()

            for page_idx in range(1, max_pages + 1):
                url = (
                    CNBLOBS_PAGINATION.format(page=page_idx)
                    if page_idx > 1
                    else f"https://www.cnblogs.com/{username}/"
                )
                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=30000)
                    page.wait_for_timeout(1500)
                except Exception as e:
                    _log_error(username, f"goto page {page_idx} failed: {e}")
                    break

                html = page.content()
                if not html or "没有更多" in html or "空空的" in html:
                    if page_idx > 1:
                        break

                page_results = _parse_homepage_html(html, username)
                if not page_results:
                    if page_idx > 1:
                        break
                for art in page_results:
                    results[art["url"]] = art
        finally:
            browser.close()
    return list(results.values())


def _parse_homepage_html(html: str, username: str) -> List[Dict]:
    """从博客园用户主页 HTML 中提取文章 URL + 标题 + 阅读数 + 评论数。"""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    articles: List[Dict] = []

    for a in soup.select(f'a[href^="/{username}/p/"]'):
        href = a.get("href", "")
        if not href:
            continue
        if not href.startswith("http"):
            href = "https://www.cnblogs.com" + href if href.startswith("/") else href
        title = a.get_text(strip=True) or ""

        # 找最近的父级 post-item / 容器，找 span.post-view-count
        parent = a.find_parent("div", class_="post-item") or a.find_parent("article") or a.find_parent()
        pv = 0
        comment_count = 0
        if parent:
            pv_span = parent.select_one("span.post-view-count")
            if pv_span:
                m = re.search(r"(\d+)", pv_span.get_text())
                if m:
                    pv = int(m.group(1))
            # 评论数常见 class：post-comment-count / comment-count
            cmt_span = parent.select_one("span.post-comment-count, span.comment-count")
            if cmt_span:
                m = re.search(r"(\d+)", cmt_span.get_text())
                if m:
                    comment_count = int(m.group(1))

        articles.append({
            "url": href,
            "title": title,
            "pv": pv,
            "comment_count": comment_count,
        })
    return articles


def collect_pv_for_client(client_id: str, username: str = DEFAULT_USERNAME) -> Dict:
    """同步抓取 → 与上次结果合并 → 写盘 data/cnblogs_pv.json。

    单篇文章失败不阻塞全局；抛出的顶层异常由调用方写 collect_errors.log。
    """
    state = _load_existing_pv_state()
    client_state = state.get("clients", {}).get(client_id, {})
    articles_state: Dict[str, Dict] = client_state.get("articles", {})
    now_iso = datetime.now().isoformat()

    try:
        scraped = _scrape_user_homepage(username)
    except Exception as e:
        _log_error(client_id, f"scrape failed: {e}")
        logger.error(f"[blogcn_pv] scrape failed for {client_id}: {e}")
        return {
            "success": False,
            "client_id": client_id,
            "username": username,
            "error": str(e),
            "scraped_count": 0,
        }

    new_count = 0
    updated_count = 0
    for art in scraped:
        url = art["url"]
        if url not in articles_state:
            articles_state[url] = {
                "pv": art["pv"],
                "comment_count": art["comment_count"],
                "title": art["title"],
                "first_seen": now_iso,
                "last_checked": now_iso,
            }
            new_count += 1
        else:
            prev = articles_state[url]
            prev["pv"] = art["pv"]
            prev["comment_count"] = art["comment_count"]
            prev["title"] = art["title"]
            prev["last_checked"] = now_iso
            updated_count += 1

    state["last_run_at"] = now_iso
    state.setdefault("clients", {})[client_id] = {
        "username": username,
        "last_run_at": now_iso,
        "scraped_count": len(scraped),
        "articles": articles_state,
    }
    try:
        _save_pv_state(state)
    except Exception as e:
        _log_error(client_id, f"save state failed: {e}")
        return {
            "success": False,
            "client_id": client_id,
            "username": username,
            "error": str(e),
            "scraped_count": len(scraped),
        }

    return {
        "success": True,
        "client_id": client_id,
        "username": username,
        "scraped_count": len(scraped),
        "new_articles": new_count,
        "updated_articles": updated_count,
        "total_articles": len(articles_state),
        "last_run_at": now_iso,
    }


async def collect_pv_for_client_async(client_id: str, username: str = DEFAULT_USERNAME) -> Dict:
    """async wrapper — 让 scheduler 可以在 asyncio 循环里调用。"""
    return await asyncio.to_thread(collect_pv_for_client, client_id, username)


if __name__ == "__main__":
    import argparse
    import sys

    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--client-id", default="youguanche")
    parser.add_argument("--username", default=DEFAULT_USERNAME)
    args = parser.parse_args()

    if args.smoke:
        result = collect_pv_for_client(args.client_id, args.username)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        parser.print_help()
        sys.exit(1)