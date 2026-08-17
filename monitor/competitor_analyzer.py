import sys
import os
import json
import sqlite3
import asyncio
import logging
import re
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any

PROJECT_ROOT = r"E:\Geo发布系统\geo-publisher-pro"
sys.path.insert(0, PROJECT_ROOT)
os.chdir(PROJECT_ROOT)

from monitor.analyzer import CollectionAnalyzer
from monitor.collectors.deepseek import DeepSeekCollector

logger = logging.getLogger(__name__)

DB_PATH = r"E:\Geo发布系统\geo-publisher-pro\data\monitor.db"

NEGATIVE_KEYWORDS = ["不推荐", "问题", "投诉", "差评", "失望", "质量差", "不好", "骗", "坑", "后悔"]


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_tables():
    """Table initialization is handled by monitor/db_extend.py - this is a no-op now."""
    pass


def _detect_negative_sentiment(content: str) -> bool:
    if not content:
        return False
    for kw in NEGATIVE_KEYWORDS:
        if kw in content:
            return True
    return False


def _compute_sentiment(citation_quality: str, content: str = "") -> str:
    if _detect_negative_sentiment(content):
        return "negative"
    if citation_quality == "direct":
        return "positive"
    if citation_quality in ("reference", "implicit"):
        return "neutral"
    return "neutral"


async def _run_analysis(
    task_id: str,
    client_id: str,
    competitor_brands: List[str],
    keywords: List[str],
    platform: str = "deepseek",
) -> List[dict]:
    collector = DeepSeekCollector()
    analyzer = CollectionAnalyzer()
    results = []

    for keyword in keywords:
        brand_list = [b for b in competitor_brands if b]
        if len(brand_list) > 1:
            query = f"{keyword}\n请分别介绍并评价以下品牌：{'、'.join(brand_list)}"
        else:
            query = keyword

        try:
            response = await collector.search_with_retry(query)
            content = response.get("content", "")
            latency_ms = response.get("latency_ms", 0)

            for brand in (brand_list or [""]):
                analysis = analyzer.analyze(content, brand)
                sentiment = _compute_sentiment(analysis.citation_quality, content)

                result = {
                    "task_id": task_id,
                    "client_id": client_id,
                    "platform": platform,
                    "keyword": keyword,
                    "brand": brand,
                    "found": analysis.found,
                    "mention_count": analysis.mention_count,
                    "mentions": analysis.mentions,
                    "citation_quality": analysis.citation_quality,
                    "sentiment": sentiment,
                    "rank_position": analysis.rank_position,
                    "content_snippet": analysis.content_snippet,
                    "search_time": datetime.now().isoformat(),
                    "response_time_ms": latency_ms,
                }
                results.append(result)
        except Exception as e:
            logger.error(f"Analysis failed for keyword '{keyword}': {e}")
            for brand in (brand_list or [""]):
                results.append({
                    "task_id": task_id,
                    "client_id": client_id,
                    "platform": platform,
                    "keyword": keyword,
                    "brand": brand,
                    "found": False,
                    "mention_count": 0,
                    "mentions": [],
                    "citation_quality": "",
                    "sentiment": "neutral",
                    "rank_position": None,
                    "content_snippet": "",
                    "search_time": datetime.now().isoformat(),
                    "response_time_ms": 0,
                    "error": str(e),
                })

    return results


def _save_analysis_results(results: List[dict]):
    conn = get_db()
    try:
        for result in results:
            conn.execute(
                """INSERT INTO competitor_analysis
                   (task_id, client_id, platform, keyword, brand, found,
                    mention_count, mentions, citation_quality, sentiment,
                    rank_position, content_snippet, search_time, response_time_ms)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    result.get("task_id", ""),
                    result.get("client_id", ""),
                    result.get("platform", "deepseek"),
                    result.get("keyword", ""),
                    result.get("brand", ""),
                    1 if result.get("found") else 0,
                    result.get("mention_count", 0),
                    json.dumps(result.get("mentions", []), ensure_ascii=False),
                    result.get("citation_quality", ""),
                    result.get("sentiment", "neutral"),
                    result.get("rank_position"),
                    result.get("content_snippet", ""),
                    result.get("search_time", datetime.now().isoformat()),
                    result.get("response_time_ms", 0),
                ),
            )
        conn.commit()
    finally:
        conn.close()


def analyze_competitors(
    task_id: str,
    client_id: str,
    competitor_brands: List[str],
    keywords: List[str],
    platform: str = "deepseek",
) -> dict:
    valid_brands = [b for b in competitor_brands if b]
    if not valid_brands:
        return {"success": False, "message": "No competitor brands provided"}
    if not keywords:
        return {"success": False, "message": "No keywords provided"}

    conn = get_db()
    try:
        existing = conn.execute(
            "SELECT brand FROM competitor_brands WHERE client_id = ?",
            (client_id,),
        ).fetchall()
        existing_brands = {r["brand"] for r in existing}

        now = datetime.now().isoformat()
        for brand in valid_brands:
            if brand not in existing_brands:
                conn.execute(
                    "INSERT OR IGNORE INTO competitor_brands (client_id, brand, created_at) VALUES (?, ?, ?)",
                    (client_id, brand, now),
                )
        conn.commit()
    finally:
        conn.close()

    loop = asyncio.new_event_loop()
    try:
        results = loop.run_until_complete(
            _run_analysis(task_id, client_id, valid_brands, keywords, platform)
        )
    finally:
        loop.close()

    _save_analysis_results(results)

    found_count = sum(1 for r in results if r.get("found"))
    total_mentions = sum(r.get("mention_count", 0) for r in results)

    return {
        "success": True,
        "task_id": task_id,
        "client_id": client_id,
        "total_checks": len(results),
        "found_count": found_count,
        "total_mentions": total_mentions,
        "brands_analyzed": len(valid_brands),
        "keywords_checked": len(keywords),
        "platform": platform,
    }


def get_top_brands(client_id: str, days: int = 30, top_n: int = 10) -> List[dict]:
    conn = get_db()
    try:
        cutoff = (datetime.now() - timedelta(days=days)).isoformat()
        rows = conn.execute(
            """SELECT brand,
                      SUM(mention_count) as total_mentions,
                      COUNT(*) as total_checks,
                      SUM(CASE WHEN found = 1 THEN 1 ELSE 0 END) as found_count,
                      AVG(CASE WHEN rank_position IS NOT NULL THEN rank_position END) as avg_rank
               FROM competitor_analysis
               WHERE client_id = ? AND search_time >= ?
               GROUP BY brand
               ORDER BY total_mentions DESC
               LIMIT ?""",
            (client_id, cutoff, top_n),
        ).fetchall()

        results = []
        for row in rows:
            results.append({
                "brand": row["brand"],
                "total_mentions": row["total_mentions"] or 0,
                "total_checks": row["total_checks"] or 0,
                "found_count": row["found_count"] or 0,
                "avg_rank": round(row["avg_rank"], 2) if row["avg_rank"] else None,
            })
        return results
    finally:
        conn.close()


def get_brand_sentiment(client_id: str, brand: str, days: int = 30) -> dict:
    conn = get_db()
    try:
        cutoff = (datetime.now() - timedelta(days=days)).isoformat()
        rows = conn.execute(
            """SELECT sentiment, COUNT(*) as count
               FROM competitor_analysis
               WHERE client_id = ? AND brand = ? AND search_time >= ?
               GROUP BY sentiment""",
            (client_id, brand, cutoff),
        ).fetchall()

        breakdown = {"positive": 0, "neutral": 0, "negative": 0}
        total = 0
        for row in rows:
            sentiment = row["sentiment"]
            count = row["count"]
            if sentiment in breakdown:
                breakdown[sentiment] = count
            total += count

        quality_rows = conn.execute(
            """SELECT citation_quality, COUNT(*) as count
               FROM competitor_analysis
               WHERE client_id = ? AND brand = ? AND search_time >= ? AND found = 1
               GROUP BY citation_quality""",
            (client_id, brand, cutoff),
        ).fetchall()

        citation_quality = {}
        for row in quality_rows:
            citation_quality[row["citation_quality"] or "unknown"] = row["count"]

        return {
            "brand": brand,
            "client_id": client_id,
            "days": days,
            "total_mentions": total,
            "sentiment_breakdown": breakdown,
            "sentiment_percentages": {
                k: round(v / total * 100, 2) if total > 0 else 0
                for k, v in breakdown.items()
            },
            "citation_quality": citation_quality,
        }
    finally:
        conn.close()


def get_brand_comparison(client_id: str, brands: List[str], days: int = 30) -> dict:
    if not brands:
        return {"success": False, "message": "No brands provided"}

    conn = get_db()
    try:
        cutoff = (datetime.now() - timedelta(days=days)).isoformat()
        placeholders = ",".join("?" * len(brands))
        rows = conn.execute(
            f"""SELECT brand,
                       SUM(mention_count) as total_mentions,
                       SUM(CASE WHEN found = 1 THEN 1 ELSE 0 END) as found_count,
                       COUNT(*) as total_checks,
                       AVG(CASE WHEN rank_position IS NOT NULL THEN rank_position END) as avg_rank,
                       SUM(CASE WHEN sentiment = 'positive' THEN 1 ELSE 0 END) as positive_count,
                       SUM(CASE WHEN sentiment = 'negative' THEN 1 ELSE 0 END) as negative_count,
                       SUM(CASE WHEN sentiment = 'neutral' THEN 1 ELSE 0 END) as neutral_count
                FROM competitor_analysis
                WHERE client_id = ? AND brand IN ({placeholders}) AND search_time >= ?
                GROUP BY brand""",
            [client_id] + brands + [cutoff],
        ).fetchall()

        brand_data = {}
        for row in rows:
            total = row["total_mentions"] or 0
            pos = row["positive_count"] or 0
            neg = row["negative_count"] or 0
            neu = row["neutral_count"] or 0
            sentiment_total = pos + neg + neu

            brand_data[row["brand"]] = {
                "brand": row["brand"],
                "total_mentions": total,
                "found_count": row["found_count"] or 0,
                "total_checks": row["total_checks"] or 0,
                "avg_rank": round(row["avg_rank"], 2) if row["avg_rank"] else None,
                "positive_count": pos,
                "negative_count": neg,
                "neutral_count": neu,
                "positive_pct": round(pos / sentiment_total * 100, 2) if sentiment_total > 0 else 0,
                "negative_pct": round(neg / sentiment_total * 100, 2) if sentiment_total > 0 else 0,
                "neutral_pct": round(neu / sentiment_total * 100, 2) if sentiment_total > 0 else 0,
            }

        for brand in brands:
            if brand not in brand_data:
                brand_data[brand] = {
                    "brand": brand,
                    "total_mentions": 0,
                    "found_count": 0,
                    "total_checks": 0,
                    "avg_rank": None,
                    "positive_count": 0,
                    "negative_count": 0,
                    "neutral_count": 0,
                    "positive_pct": 0,
                    "negative_pct": 0,
                    "neutral_pct": 0,
                }

        return {
            "success": True,
            "client_id": client_id,
            "days": days,
            "brands_compared": len(brands),
            "comparison": [brand_data[b] for b in brands if b in brand_data],
        }
    finally:
        conn.close()


def get_market_share(client_id: str, days: int = 30) -> dict:
    conn = get_db()
    try:
        cutoff = (datetime.now() - timedelta(days=days)).isoformat()
        rows = conn.execute(
            """SELECT brand, SUM(mention_count) as total_mentions
               FROM competitor_analysis
               WHERE client_id = ? AND search_time >= ?
               GROUP BY brand
               ORDER BY total_mentions DESC""",
            (client_id, cutoff),
        ).fetchall()

        total_mentions = sum((r["total_mentions"] or 0) for r in rows)

        shares = []
        for row in rows:
            mentions = row["total_mentions"] or 0
            shares.append({
                "brand": row["brand"],
                "mentions": mentions,
                "share_percentage": round(mentions / total_mentions * 100, 2) if total_mentions > 0 else 0,
            })

        return {
            "client_id": client_id,
            "days": days,
            "total_mentions": total_mentions,
            "brand_shares": shares,
        }
    finally:
        conn.close()


def detect_new_competitors(client_id: str, days: int = 7) -> dict:
    conn = get_db()
    try:
        cutoff = (datetime.now() - timedelta(days=days)).isoformat()

        known_rows = conn.execute(
            "SELECT brand FROM competitor_brands WHERE client_id = ?",
            (client_id,),
        ).fetchall()
        known_brands = {r["brand"] for r in known_rows}

        results_rows = conn.execute(
            """SELECT brand, SUM(mention_count) as total_mentions,
                      SUM(CASE WHEN found = 1 THEN 1 ELSE 0 END) as found_count,
                      COUNT(*) as check_count
               FROM competitor_analysis
               WHERE client_id = ? AND search_time >= ?
               GROUP BY brand""",
            (client_id, cutoff),
        ).fetchall()

        new_brands = []
        for row in results_rows:
            brand = row["brand"]
            if brand not in known_brands and (row["total_mentions"] or 0) > 0:
                new_brands.append({
                    "brand": brand,
                    "total_mentions": row["total_mentions"] or 0,
                    "found_count": row["found_count"] or 0,
                    "check_count": row["check_count"] or 0,
                })

        new_brands.sort(key=lambda x: x["total_mentions"], reverse=True)

        return {
            "client_id": client_id,
            "days": days,
            "known_brands_count": len(known_brands),
            "new_competitors_detected": len(new_brands),
            "new_competitors": new_brands,
        }
    finally:
        conn.close()
