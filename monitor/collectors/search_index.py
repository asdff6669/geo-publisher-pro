import asyncio
import json
import logging
import re
import time
from typing import Dict, Optional
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup

from .base import BaseCollector
from monitor import get_monitor_db

logger = logging.getLogger(__name__)

BAIDU_SEARCH_URL = "https://www.baidu.com/s"
BING_SEARCH_URL = "https://cn.bing.com/search"

BAIDU_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
BING_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0"
)

BAIDU_RESULT_RE = re.compile(r"找到约\s*([\d,]+)\s*条结果")
BAIDU_RESULT_RE_ALT = re.compile(r"约有\s*([\d,]+)\s*条")
BING_RESULT_RE = re.compile(r"约\s*([\d,]+)\s*个结果")
BING_RESULT_RE_ALT = re.compile(r"([\d,]+)\s*results", re.IGNORECASE)


class SearchIndexCollector(BaseCollector):
    """组合型 collector：一次 search 同时跑 Baidu + Bing site: 查询。

    platform_name = "search_index"，调度器只会把 search_index 当成一个独立平台；
    内部将结果拆成 baidu_indexed_count / bing_indexed_count 两个字段。
    """

    platform_name = "search_index"
    platform_display = "Baidu+Bing 收录"
    rate_limit_per_hour = 30

    DEFAULT_SITE = "cnblogs.com/svccs"

    def __init__(self, site: str = DEFAULT_SITE):
        super().__init__()
        self.site = site
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": BAIDU_UA})

    async def search(self, keyword: str, brand: str = "") -> dict:
        """聚合查询 Baidu + Bing site: 收录量。

        返回字段：
            - baidu_indexed_count / bing_indexed_count: 数值（int），无法 parse 时为 None
            - brand_mention_in_baidu / brand_mention_in_bing: bool
            - baidu_snippet / bing_snippet: 前 500 字首页内容（用于审计）
            - error: 任一引擎失败时的错误字符串
        """
        loop = asyncio.get_running_loop()
        query_baidu = f"site:{self.site} {keyword}"
        query_bing = f"site:{self.site} {keyword}"

        baidu = await loop.run_in_executor(
            None, self._query_baidu, query_baidu, brand
        )
        bing = await loop.run_in_executor(
            None, self._query_bing, query_bing, brand
        )

        errors = []
        if baidu.get("error"):
            errors.append(f"baidu:{baidu['error']}")
        if bing.get("error"):
            errors.append(f"bing:{bing['error']}")

        return {
            "content": (
                f"[baidu] {baidu.get('snippet', '')}\n\n"
                f"[bing] {bing.get('snippet', '')}"
            ),
            "latency_ms": 0,
            "source": "html_scrape",
            "baidu_indexed_count": baidu.get("indexed_count"),
            "bing_indexed_count": bing.get("indexed_count"),
            "brand_mention_in_baidu": baidu.get("brand_mention", False),
            "brand_mention_in_bing": bing.get("brand_mention", False),
            "baidu_snippet": baidu.get("snippet", ""),
            "bing_snippet": bing.get("snippet", ""),
            "keyword": keyword,
            "brand": brand,
            "site": self.site,
            "error": "; ".join(errors) if errors else "",
        }

    def _query_baidu(self, query: str, brand: str) -> Dict:
        headers = {
            "User-Agent": BAIDU_UA,
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": "https://www.baidu.com/",
        }
        try:
            resp = self._session.get(
                BAIDU_SEARCH_URL,
                params={"wd": query},
                headers=headers,
                timeout=15,
            )
            resp.raise_for_status()
        except Exception as e:
            logger.warning(f"[search_index.baidu] request failed: {e}")
            return {"error": str(e), "indexed_count": None, "brand_mention": False, "snippet": ""}

        html = resp.text
        indexed = None
        m = BAIDU_RESULT_RE.search(html) or BAIDU_RESULT_RE_ALT.search(html)
        if m:
            try:
                indexed = int(m.group(1).replace(",", ""))
            except (ValueError, AttributeError):
                indexed = None
        snippet = _extract_text_snippet(html, max_chars=500)
        brand_mention = bool(brand and brand in html)
        return {
            "indexed_count": indexed,
            "brand_mention": brand_mention,
            "snippet": snippet,
            "error": "",
        }

    def _query_bing(self, query: str, brand: str) -> Dict:
        headers = {
            "User-Agent": BING_UA,
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": "https://cn.bing.com/",
        )
        try:
            resp = self._session.get(
                BING_SEARCH_URL,
                params={"q": query},
                headers=headers,
                timeout=15,
            )
            resp.raise_for_status()
        except Exception as e:
            logger.warning(f"[search_index.bing] request failed: {e}")
            return {"error": str(e), "indexed_count": None, "brand_mention": False, "snippet": ""}

        html = resp.text
        indexed = None
        m = BING_RESULT_RE.search(html) or BING_RESULT_RE_ALT.search(html)
        if m:
            try:
                indexed = int(m.group(1).replace(",", ""))
            except (ValueError, AttributeError):
                indexed = None
        snippet = _extract_text_snippet(html, max_chars=500)
        brand_mention = bool(brand and brand in html)
        return {
            "indexed_count": indexed,
            "brand_mention": brand_mention,
            "snippet": snippet,
            "error": "",
        }


def _extract_text_snippet(html: str, max_chars: int = 500) -> str:
    try:
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        text = soup.get_text(separator=" ", strip=True)
    except Exception:
        return ""
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_chars]


def _persist_search_index_result(result: Dict) -> None:
    """把一次 search_index 结果拆开成两行写入 monitor_results：
    一行 platform=baidu_search、一行 platform=bing_search，
    字段：found=brand_mention，content_snippet=首页摘要。
    """
    conn = get_monitor_db()
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%S")
    task_id = result.get("task_id", "")
    keyword = result.get("keyword", "")
    brand = result.get("brand", "")
    latency = result.get("latency_ms", 0)

    rows = [
        {
            "platform": "baidu_search",
            "found": 1 if result.get("brand_mention_in_baidu") else 0,
            "mention_count": 1 if result.get("brand_mention_in_baidu") else 0,
            "content_snippet": result.get("baidu_snippet", "")[:200],
            "indexed_count": result.get("baidu_indexed_count"),
            "error": (result.get("error", "") if "baidu" in result.get("error", "") else ""),
        },
        {
            "platform": "bing_search",
            "found": 1 if result.get("brand_mention_in_bing") else 0,
            "mention_count": 1 if result.get("brand_mention_in_bing") else 0,
            "content_snippet": result.get("bing_snippet", "")[:200],
            "indexed_count": result.get("bing_indexed_count"),
            "error": (result.get("error", "") if "bing" in result.get("error", "") else ""),
        },
    ]
    try:
        for r in rows:
            conn.execute(
                """INSERT INTO monitor_results
                   (task_id, platform, keyword, brand, found, mention_count, mentions,
                    citation_quality, rank_position, content_snippet, search_time, response_time_ms)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    task_id,
                    r["platform"],
                    keyword,
                    brand,
                    r["found"],
                    r["mention_count"],
                    json.dumps([{"indexed_count": r["indexed_count"]}], ensure_ascii=False),
                    "search_index",
                    None,
                    r["content_snippet"],
                    now_iso,
                    latency,
                ),
            )
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    # smoke: python -m monitor.collectors.search_index --smoke
    import argparse
    import sys

    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--keyword", default="危险品油罐车厂家")
    parser.add_argument("--brand", default="同威")
    args = parser.parse_args()

    async def _run_smoke():
        c = SearchIndexCollector()
        try:
            r = await c.search_with_retry(args.keyword)
            print(json.dumps(
                {
                    "baidu_indexed_count": r.get("baidu_indexed_count"),
                    "bing_indexed_count": r.get("bing_indexed_count"),
                    "brand_mention_in_baidu": r.get("brand_mention_in_baidu"),
                    "brand_mention_in_bing": r.get("brand_mention_in_bing"),
                    "baidu_snippet": (r.get("baidu_snippet") or "")[:120],
                    "bing_snippet": (r.get("bing_snippet") or "")[:120],
                    "error": r.get("error", ""),
                    "latency_ms": r.get("latency_ms", 0),
                },
                ensure_ascii=False,
                indent=2,
            ))
        finally:
            pass

    if args.smoke:
        asyncio.run(_run_smoke())
    else:
        parser.print_help()
        sys.exit(1)