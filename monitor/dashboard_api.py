"""GEO Dashboard API Module

Provides aggregated statistics and time-series data for the GEO monitoring dashboard.
All functions accept a client_id (mapped to monitor_tasks.id / monitor_results.task_id)
and return JSON-serializable dictionaries ready for API responses.
"""

import csv
import io
import hashlib
import sqlite3
import json
from datetime import datetime, timedelta
from collections import defaultdict
from typing import Optional

DB_PATH = r"E:\Geo发布系统\geo-publisher-pro\data\monitor.db"

SENTIMENT_WEIGHTS = {
    "direct": 1.0,
    "reference": 0.6,
    "implicit": 0.2,
}


def _get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _date_range(days: int, end_date: Optional[datetime] = None) -> tuple[str, str]:
    end = end_date or datetime.now()
    start = end - timedelta(days=days)
    return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")


def _date_range_iso(days: int, end_date: Optional[datetime] = None) -> tuple[str, str]:
    end = end_date or datetime.now()
    start = end - timedelta(days=days)
    return start.strftime("%Y-%m-%dT%H:%M:%S"), end.strftime("%Y-%m-%dT%H:%M:%S")


def _base_task_filter(client_id: str) -> tuple[str, list]:
    return "task_id = ?", [client_id]


def _get_task_brands(conn: sqlite3.Connection, client_id: str) -> list[str]:
    row = conn.execute("SELECT brands FROM monitor_tasks WHERE id = ?", (client_id,)).fetchone()
    if not row or not row[0]:
        return []
    try:
        return json.loads(row[0])
    except (json.JSONDecodeError, TypeError):
        return []


def _compute_sentiment(total_mentions: int, direct: int, reference: int, implicit: int) -> dict:
    if total_mentions == 0:
        return {"score": 0.0, "label": "neutral", "positive_rate": 0.0}
    weighted = (
        SENTIMENT_WEIGHTS["direct"] * direct
        + SENTIMENT_WEIGHTS["reference"] * reference
        + SENTIMENT_WEIGHTS["implicit"] * implicit
    )
    max_possible = total_mentions * SENTIMENT_WEIGHTS["direct"]
    score = weighted / max_possible if max_possible > 0 else 0.0
    positive_rate = (direct + reference) / total_mentions if total_mentions > 0 else 0.0
    if score >= 0.6:
        label = "positive"
    elif score >= 0.3:
        label = "neutral"
    else:
        label = "negative"
    return {"score": round(score, 3), "label": label, "positive_rate": round(positive_rate, 3)}


def get_dashboard_stats(client_id: str, days: int = 30) -> dict:
    """Return overall dashboard statistics including totals, today's new, and daily trends."""
    conn = _get_connection()
    try:
        task_filter, task_params = _base_task_filter(client_id)
        start_iso, end_iso = _date_range_iso(days)
        today_start = datetime.now().strftime("%Y-%m-%dT00:00:00")

        where = f"WHERE {task_filter} AND search_time >= ? AND search_time < ?"
        params = task_params + [start_iso, end_iso]

        row = conn.execute(
            f"SELECT COUNT(*) as total, COALESCE(SUM(mention_count), 0) as mentions "
            f"FROM monitor_results {where}",
            params,
        ).fetchone()
        total_records = row["total"]
        total_mentions = row["mentions"]

        today_params = task_params + [today_start, end_iso]
        row = conn.execute(
            f"SELECT COUNT(*) as today_new FROM monitor_results "
            f"WHERE {task_filter} AND search_time >= ? AND search_time < ?",
            today_params,
        ).fetchone()
        today_new = row["today_new"]

        row = conn.execute(
            f"SELECT COUNT(DISTINCT platform) as platforms FROM monitor_results {where}", params
        ).fetchone()
        platform_count = row["platforms"]

        row = conn.execute(
            f"SELECT COUNT(DISTINCT keyword) as keywords FROM monitor_results {where}", params
        ).fetchone()
        total_keywords = row["keywords"]

        rows = conn.execute(
            f"SELECT DATE(search_time) as day, COALESCE(SUM(mention_count), 0) as mentions "
            f"FROM monitor_results {where} GROUP BY day ORDER BY day ASC",
            params,
        ).fetchall()
        daily_trend = [{"date": r["day"], "mentions": r["mentions"]} for r in rows]

        # 情感分布统计
        sentiment_rows = conn.execute(
            f"SELECT sentiment, COUNT(*) as cnt FROM monitor_sentiment {where} GROUP BY sentiment",
            params,
        ).fetchall()
        sentiment_dist = {r["sentiment"]: r["cnt"] for r in sentiment_rows}

        # TOP排名统计
        top_rows = conn.execute(
            f"""SELECT
                  SUM(top1) as top1, SUM(top2) as top2, SUM(top3) as top3,
                  SUM(top4) as top4, SUM(top5) as top5, SUM(top10) as top10,
                  SUM(top20) as top20
                FROM monitor_top_rankings {where}""",
            params,
        ).fetchone()
        top_stats = {
            "top1": top_rows["top1"] or 0,
            "top2": top_rows["top2"] or 0,
            "top3": top_rows["top3"] or 0,
            "top4": top_rows["top4"] or 0,
            "top5": top_rows["top5"] or 0,
            "top10": top_rows["top10"] or 0,
            "top20": top_rows["top20"] or 0,
        }

        # 曝光度统计
        exposure_rows = conn.execute(
            f"""SELECT
                  COALESCE(SUM(phone_exposure), 0) as phone,
                  COALESCE(SUM(website_exposure), 0) as website
                FROM monitor_exposure_stats {where}""",
            params,
        ).fetchone()
        exposure_stats = {
            "phone_exposure": exposure_rows["phone"],
            "website_exposure": exposure_rows["website"],
        }

        return {
            "client_id": client_id,
            "days": days,
            "total_records": total_records,
            "total_mentions": total_mentions,
            "today_new": today_new,
            "platform_count": platform_count,
            "total_keywords": total_keywords,
            "daily_trend": daily_trend,
            "sentiment_distribution": sentiment_dist,
            "top_rank_stats": top_stats,
            "exposure_stats": exposure_stats,
        }
    finally:
        conn.close()


def get_platform_distribution(client_id: str, days: int = 30) -> dict:
    """Return mention and record counts grouped by platform (all 11 platforms)."""
    conn = _get_connection()
    try:
        task_filter, task_params = _base_task_filter(client_id)
        start_iso, end_iso = _date_range_iso(days)
        where = f"WHERE {task_filter} AND search_time >= ? AND search_time < ?"
        params = task_params + [start_iso, end_iso]

        rows = conn.execute(
            f"SELECT platform, COUNT(*) as records, COALESCE(SUM(mention_count), 0) as mentions "
            f"FROM monitor_results {where} GROUP BY platform ORDER BY mentions DESC",
            params,
        ).fetchall()

        distribution = [
            {"platform": r["platform"], "records": r["records"], "mentions": r["mentions"]}
            for r in rows
        ]
        total = sum(d["mentions"] for d in distribution)
        for d in distribution:
            d["percentage"] = round(d["mentions"] / total * 100, 2) if total > 0 else 0.0

        return {
            "client_id": client_id,
            "days": days,
            "total_mentions": total,
            "platforms": distribution,
        }
    finally:
        conn.close()


def get_top_keywords(client_id: str, days: int = 30, limit: int = 20) -> dict:
    """Return top keywords ranked by total mention count within the time window."""
    conn = _get_connection()
    try:
        task_filter, task_params = _base_task_filter(client_id)
        start_iso, end_iso = _date_range_iso(days)
        where = f"WHERE {task_filter} AND search_time >= ? AND search_time < ?"
        params = task_params + [start_iso, end_iso]

        rows = conn.execute(
            f"SELECT keyword, COALESCE(SUM(mention_count), 0) as mentions, "
            f"COUNT(DISTINCT platform) as platforms, COUNT(*) as records "
            f"FROM monitor_results {where} "
            f"GROUP BY keyword ORDER BY mentions DESC LIMIT ?",
            params + [limit],
        ).fetchall()

        keywords = [
            {
                "keyword": r["keyword"],
                "mentions": r["mentions"],
                "platforms": r["platforms"],
                "records": r["records"],
            }
            for r in rows
        ]

        return {
            "client_id": client_id,
            "days": days,
            "limit": limit,
            "total": len(keywords),
            "keywords": keywords,
        }
    finally:
        conn.close()


def get_keyword_trend(client_id: str, keyword: str, days: int = 30) -> dict:
    """Return daily mention trend for a specific keyword, broken down by platform."""
    conn = _get_connection()
    try:
        task_filter, task_params = _base_task_filter(client_id)
        start_iso, end_iso = _date_range_iso(days)
        where = f"WHERE {task_filter} AND search_time >= ? AND search_time < ? AND keyword = ?"
        params = task_params + [start_iso, end_iso, keyword]

        rows = conn.execute(
            f"SELECT DATE(search_time) as day, platform, "
            f"COALESCE(SUM(mention_count), 0) as mentions "
            f"FROM monitor_results {where} "
            f"GROUP BY day, platform ORDER BY day ASC",
            params,
        ).fetchall()

        by_date = defaultdict(lambda: {"date": "", "mentions": 0, "platforms": {}})
        for r in rows:
            day = r["day"]
            by_date[day]["date"] = day
            by_date[day]["mentions"] += r["mentions"]
            by_date[day]["platforms"][r["platform"]] = r["mentions"]

        trend = [by_date[d] for d in sorted(by_date)]
        total_mentions = sum(d["mentions"] for d in trend)

        return {
            "client_id": client_id,
            "keyword": keyword,
            "days": days,
            "total_mentions": total_mentions,
            "daily_trend": trend,
        }
    finally:
        conn.close()


def get_collection_details(
    client_id: str,
    page: int = 1,
    per_page: int = 50,
    platform: Optional[str] = None,
    found_only: bool = False,
    keyword: Optional[str] = None,
) -> dict:
    """Return paginated collection results with optional platform/found/keyword filters."""
    conn = _get_connection()
    try:
        task_filter, task_params = _base_task_filter(client_id)
        conditions = [task_filter]
        params: list = list(task_params)

        if platform:
            conditions.append("platform = ?")
            params.append(platform)
        if found_only:
            conditions.append("found = 1")
        if keyword:
            conditions.append("keyword LIKE ?")
            params.append(f"%{keyword}%")

        where = "WHERE " + " AND ".join(conditions)

        row = conn.execute(f"SELECT COUNT(*) as cnt FROM monitor_results {where}", params).fetchone()
        total = row["cnt"]

        total_pages = max(1, (total + per_page - 1) // per_page)
        page = max(1, min(page, total_pages))
        offset = (page - 1) * per_page

        rows = conn.execute(
            f"SELECT id, platform, keyword, brand, found, mention_count, "
            f"citation_quality, rank_position, content_snippet, search_time, "
            f"sentiment, sentiment_score "
            f"FROM monitor_results {where} "
            f"ORDER BY search_time DESC LIMIT ? OFFSET ?",
            params + [per_page, offset],
        ).fetchall()

        items = []
        for r in rows:
            items.append(
                {
                    "id": r["id"],
                    "platform": r["platform"],
                    "keyword": r["keyword"],
                    "brand": r["brand"],
                    "found": bool(r["found"]),
                    "mention_count": r["mention_count"],
                    "citation_quality": r["citation_quality"],
                    "rank_position": r["rank_position"],
                    "content_snippet": r["content_snippet"],
                    "search_time": r["search_time"],
                    "sentiment": r.get("sentiment", "neutral"),
                    "sentiment_score": r.get("sentiment_score", 0.0),
                }
            )

        return {
            "client_id": client_id,
            "page": page,
            "per_page": per_page,
            "total": total,
            "total_pages": total_pages,
            "has_next": page < total_pages,
            "has_prev": page > 1,
            "items": items,
        }
    finally:
        conn.close()


def get_alerts(client_id: str, unread_only: bool = False, limit: int = 50) -> dict:
    """Return monitoring alerts for a client, optionally filtered to unread."""
    conn = _get_connection()
    try:
        conditions = ["task_id = ?"]
        params: list = [client_id]
        if unread_only:
            conditions.append("is_read = 0")
        where = "WHERE " + " AND ".join(conditions)

        rows = conn.execute(
            f"SELECT id, alert_type, message, data, created_at, is_read "
            f"FROM monitor_alerts {where} "
            f"ORDER BY created_at DESC LIMIT ?",
            params + [limit],
        ).fetchall()

        alerts = []
        for r in rows:
            alerts.append(
                {
                    "id": r["id"],
                    "alert_type": r["alert_type"],
                    "message": r["message"],
                    "data": json.loads(r["data"]) if r["data"] else {},
                    "created_at": r["created_at"],
                    "is_read": bool(r["is_read"]),
                }
            )

        row = conn.execute(
            f"SELECT COUNT(*) as unread FROM monitor_alerts WHERE task_id = ? AND is_read = 0",
            (client_id,),
        ).fetchone()

        return {
            "client_id": client_id,
            "unread_only": unread_only,
            "total": len(alerts),
            "unread_count": row["unread"],
            "alerts": alerts,
        }
    finally:
        conn.close()


def get_competitor_summary(client_id: str, days: int = 30) -> dict:
    """Return TOP5 brands by mention volume with rank and sentiment analysis."""
    conn = _get_connection()
    try:
        task_filter, task_params = _base_task_filter(client_id)
        start_iso, end_iso = _date_range_iso(days)
        where = f"WHERE {task_filter} AND search_time >= ? AND search_time < ?"
        params = task_params + [start_iso, end_iso]

        brands = _get_task_brands(conn, client_id)

        rows = conn.execute(
            f"SELECT brand, COALESCE(SUM(mention_count), 0) as mentions, "
            f"COUNT(DISTINCT keyword) as keyword_count, "
            f"AVG(CASE WHEN rank_position > 0 THEN rank_position END) as avg_rank, "
            f"SUM(CASE WHEN citation_quality = 'direct' THEN 1 ELSE 0 END) as direct, "
            f"SUM(CASE WHEN citation_quality = 'reference' THEN 1 ELSE 0 END) as reference, "
            f"SUM(CASE WHEN citation_quality = 'implicit' THEN 1 ELSE 0 END) as implicit "
            f"FROM monitor_results {where} "
            f"GROUP BY brand ORDER BY mentions DESC LIMIT 5",
            params,
        ).fetchall()

        top_brands = []
        for i, r in enumerate(rows):
            sentiment = _compute_sentiment(
                r["mentions"], r["direct"], r["reference"], r["implicit"]
            )
            top_brands.append(
                {
                    "rank": i + 1,
                    "brand": r["brand"],
                    "mentions": r["mentions"],
                    "keyword_count": r["keyword_count"],
                    "avg_rank": round(r["avg_rank"], 2) if r["avg_rank"] else None,
                    "citation_quality": {
                        "direct": r["direct"],
                        "reference": r["reference"],
                        "implicit": r["implicit"],
                    },
                    "sentiment": sentiment,
                    "is_monitored": r["brand"] in brands,
                }
            )

        row = conn.execute(
            f"SELECT COUNT(DISTINCT brand) as total_brands, "
            f"COALESCE(SUM(mention_count), 0) as total_mentions "
            f"FROM monitor_results {where}",
            params,
        ).fetchone()

        return {
            "client_id": client_id,
            "days": days,
            "total_brands": row["total_brands"],
            "total_mentions": row["total_mentions"],
            "top5": top_brands,
            "monitored_brands": brands,
        }
    finally:
        conn.close()


# ==================== 新增API函数 ====================


def get_distillation_words(client_id: str, days: int = 30, limit: int = 50) -> dict:
    """返回TOP蒸馏词（AI描述品牌的关键短语）"""
    conn = _get_connection()
    try:
        task_filter, task_params = _base_task_filter(client_id)
        start_iso, end_iso = _date_range_iso(days)
        where = f"WHERE {task_filter} AND first_seen >= ? AND first_seen < ?"
        params = task_params + [start_iso, end_iso]

        rows = conn.execute(
            f"""SELECT distillation_word,
                       SUM(mention_count) as total_count,
                       COUNT(DISTINCT platform) as platform_count,
                       MIN(first_seen) as first_seen,
                       MAX(last_seen) as last_seen
                FROM monitor_distillation_words {where}
                GROUP BY distillation_word
                ORDER BY total_count DESC LIMIT ?""",
            params + [limit],
        ).fetchall()

        words = [
            {
                "word": r["distillation_word"],
                "total_count": r["total_count"],
                "platform_count": r["platform_count"],
                "first_seen": r["first_seen"],
                "last_seen": r["last_seen"],
            }
            for r in rows
        ]

        return {
            "client_id": client_id,
            "days": days,
            "limit": limit,
            "total": len(words),
            "distillation_words": words,
        }
    finally:
        conn.close()


def get_exposure_stats(client_id: str, days: int = 30) -> dict:
    """返回电话/网址曝光度趋势"""
    conn = _get_connection()
    try:
        task_filter, task_params = _base_task_filter(client_id)
        start_iso, end_iso = _date_range_iso(days)
        where = f"WHERE {task_filter} AND search_time >= ? AND search_time < ?"
        params = task_params + [start_iso, end_iso]

        # 总体曝光统计
        row = conn.execute(
            f"""SELECT
                  COALESCE(SUM(phone_exposure), 0) as total_phone,
                  COALESCE(SUM(website_exposure), 0) as total_website,
                  COUNT(*) as total_records
                FROM monitor_exposure_stats {where}""",
            params,
        ).fetchone()

        total_phone = row["total_phone"]
        total_website = row["total_website"]
        total_records = row["total_records"]

        # 按平台分布
        platform_rows = conn.execute(
            f"""SELECT platform,
                      COALESCE(SUM(phone_exposure), 0) as phone,
                      COALESCE(SUM(website_exposure), 0) as website
                FROM monitor_exposure_stats {where}
                GROUP BY platform ORDER BY phone + website DESC""",
            params,
        ).fetchall()

        platform_dist = [
            {
                "platform": r["platform"],
                "phone_exposure": r["phone"],
                "website_exposure": r["website"],
            }
            for r in platform_rows
        ]

        # 按日期趋势
        trend_rows = conn.execute(
            f"""SELECT DATE(search_time) as day,
                      COALESCE(SUM(phone_exposure), 0) as phone,
                      COALESCE(SUM(website_exposure), 0) as website
                FROM monitor_exposure_stats {where}
                GROUP BY day ORDER BY day ASC""",
            params,
        ).fetchall()

        trend = [
            {"date": r["day"], "phone_exposure": r["phone"], "website_exposure": r["website"]}
            for r in trend_rows
        ]

        return {
            "client_id": client_id,
            "days": days,
            "total_phone_exposure": total_phone,
            "total_website_exposure": total_website,
            "total_records": total_records,
            "phone_rate": round(total_phone / total_records * 100, 2) if total_records > 0 else 0.0,
            "website_rate": round(total_website / total_records * 100, 2) if total_records > 0 else 0.0,
            "platform_distribution": platform_dist,
            "trend": trend,
        }
    finally:
        conn.close()


def get_sentiment_trend(client_id: str, days: int = 30) -> dict:
    """返回情感分析趋势（正面/中性/负面随时间变化）"""
    conn = _get_connection()
    try:
        task_filter, task_params = _base_task_filter(client_id)
        start_iso, end_iso = _date_range_iso(days)
        where = f"WHERE {task_filter} AND search_time >= ? AND search_time < ?"
        params = task_params + [start_iso, end_iso]

        rows = conn.execute(
            f"""SELECT DATE(search_time) as day,
                      sentiment,
                      COUNT(*) as cnt
                FROM monitor_sentiment {where}
                GROUP BY day, sentiment ORDER BY day ASC""",
            params,
        ).fetchall()

        by_date = defaultdict(lambda: {"date": "", "positive": 0, "neutral": 0, "negative": 0, "total": 0})
        for r in rows:
            day = r["day"]
            by_date[day]["date"] = day
            by_date[day][r["sentiment"]] = r["cnt"]
            by_date[day]["total"] += r["cnt"]

        trend = [by_date[d] for d in sorted(by_date)]
        for d in trend:
            if d["total"] > 0:
                d["positive_rate"] = round(d["positive"] / d["total"] * 100, 2)
                d["negative_rate"] = round(d["negative"] / d["total"] * 100, 2)
            else:
                d["positive_rate"] = 0.0
                d["negative_rate"] = 0.0

        # 总体情感分布
        total_rows = conn.execute(
            f"SELECT sentiment, COUNT(*) as cnt FROM monitor_sentiment {where} GROUP BY sentiment",
            params,
        ).fetchall()
        total_dist = {r["sentiment"]: r["cnt"] for r in total_rows}
        total_all = sum(total_dist.values())

        return {
            "client_id": client_id,
            "days": days,
            "total_records": total_all,
            "overall_distribution": total_dist,
            "positive_rate": round(total_dist.get("positive", 0) / total_all * 100, 2) if total_all > 0 else 0.0,
            "negative_rate": round(total_dist.get("negative", 0) / total_all * 100, 2) if total_all > 0 else 0.0,
            "daily_trend": trend,
        }
    finally:
        conn.close()


def get_top_ranking_stats(client_id: str, days: int = 30) -> dict:
    """返回TOP1~TOP20排名统计"""
    conn = _get_connection()
    try:
        task_filter, task_params = _base_task_filter(client_id)
        start_iso, end_iso = _date_range_iso(days)
        where = f"WHERE {task_filter} AND search_time >= ? AND search_time < ?"
        params = task_params + [start_iso, end_iso]

        row = conn.execute(
            f"""SELECT
                  SUM(top1) as top1, SUM(top2) as top2, SUM(top3) as top3,
                  SUM(top4) as top4, SUM(top5) as top5, SUM(top10) as top10,
                  SUM(top20) as top20
                FROM monitor_top_rankings {where}""",
            params,
        ).fetchone()

        top_stats = {
            "top1": row["top1"] or 0,
            "top2": row["top2"] or 0,
            "top3": row["top3"] or 0,
            "top4": row["top4"] or 0,
            "top5": row["top5"] or 0,
            "top10": row["top10"] or 0,
            "top20": row["top20"] or 0,
        }
        total = sum(top_stats.values())

        # 计算各TOP级别占比
        percentages = {}
        for key, val in top_stats.items():
            percentages[key] = round(val / total * 100, 2) if total > 0 else 0.0

        # 按平台分布
        platform_rows = conn.execute(
            f"""SELECT platform,
                      SUM(top1) as top1, SUM(top2) as top2, SUM(top3) as top3,
                      SUM(top10) as top10
                FROM monitor_top_rankings {where}
                GROUP BY platform ORDER BY top1 + top2 + top3 DESC""",
            params,
        ).fetchall()

        platform_dist = [
            {
                "platform": r["platform"],
                "top1": r["top1"] or 0,
                "top2": r["top2"] or 0,
                "top3": r["top3"] or 0,
                "top10": r["top10"] or 0,
            }
            for r in platform_rows
        ]

        return {
            "client_id": client_id,
            "days": days,
            "total_ranked": total,
            "top_stats": top_stats,
            "percentages": percentages,
            "platform_distribution": platform_dist,
        }
    finally:
        conn.close()


def export_data(client_id: str, format: str = "json") -> dict:
    """导出监测数据为JSON或CSV格式"""
    conn = _get_connection()
    try:
        task_filter, task_params = _base_task_filter(client_id)

        rows = conn.execute(
            f"""SELECT id, platform, keyword, brand, found, mention_count,
                       citation_quality, rank_position, content_snippet, search_time,
                       sentiment, sentiment_score, response_time_ms
                FROM monitor_results
                WHERE {task_filter}
                ORDER BY search_time DESC""",
            task_params,
        ).fetchall()

        data = []
        for r in rows:
            data.append({
                "id": r["id"],
                "platform": r["platform"],
                "keyword": r["keyword"],
                "brand": r["brand"],
                "found": bool(r["found"]),
                "mention_count": r["mention_count"],
                "citation_quality": r["citation_quality"],
                "rank_position": r["rank_position"],
                "content_snippet": r["content_snippet"],
                "search_time": r["search_time"],
                "sentiment": r.get("sentiment", "neutral"),
                "sentiment_score": r.get("sentiment_score", 0.0),
                "response_time_ms": r["response_time_ms"],
            })

        if format.lower() == "csv":
            output = io.StringIO()
            writer = csv.DictWriter(output, fieldnames=data[0].keys() if data else [])
            writer.writeheader()
            writer.writerows(data)
            return {
                "client_id": client_id,
                "format": "csv",
                "total_records": len(data),
                "csv_content": output.getvalue(),
            }

        return {
            "client_id": client_id,
            "format": "json",
            "total_records": len(data),
            "data": data,
        }
    finally:
        conn.close()


def generate_share_sign(client_id: str) -> dict:
    """生成分享签名（用于公开数据分享）"""
    conn = _get_connection()
    try:
        # 生成基于client_id的唯一签名
        sign_str = f"{client_id}_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        sign = hashlib.sha256(sign_str.encode()).hexdigest()[:16]

        now = datetime.now().isoformat()
        conn.execute(
            """INSERT OR REPLACE INTO monitor_share_signs (task_id, sign, created_at)
               VALUES (?, ?, ?)""",
            (client_id, sign, now),
        )
        conn.commit()

        return {
            "client_id": client_id,
            "sign": sign,
            "created_at": now,
        }
    finally:
        conn.close()


if __name__ == "__main__":
    import sys

    client = sys.argv[1] if len(sys.argv) > 1 else "245917d1-706e-4eb5-919a-e489a44bde86"
    print(json.dumps(get_dashboard_stats(client), ensure_ascii=False, indent=2))
