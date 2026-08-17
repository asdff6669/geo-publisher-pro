import logging
import json
import uuid
import time
import random
import asyncio
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from dataclasses import dataclass

from monitor import get_monitor_db, MONITOR_PLATFORMS
from monitor.analyzer import CollectionAnalyzer
from monitor.alerter import Alerter
from monitor.collectors.deepseek import DeepSeekCollector
from monitor.collectors.doubao import DoubaoCollector
from monitor.collectors.wenxin import WenxinCollector
from monitor.collectors.qianwen import QianwenCollector
from monitor.collectors.kimi import KimiCollector
from monitor.collectors.xunfei import XunfeiCollector
from monitor.collectors.kua_ke import KuaKeCollector
from monitor.collectors.baidu_ai import BaiduAICollector
from monitor.collectors.douyin_ai import DouyinAICollector
from monitor.collectors.nami_ai import NamiAICollector
from monitor.collectors.yuanbao import YuanbaoCollector

logger = logging.getLogger(__name__)

# 任务频率 → 最小运行间隔；无法识别的频率按 daily 处理
FREQUENCY_INTERVALS = {
    "daily": timedelta(days=1),
    "hourly": timedelta(hours=1),
    "weekly": timedelta(days=7),
}

# 所有采集器类的映射
COLLECTOR_MAPPING = {
    "deepseek": DeepSeekCollector,
    "doubao": DoubaoCollector,
    "wenxin": WenxinCollector,
    "qianwen": QianwenCollector,
    "kimi": KimiCollector,
    "xunfei": XunfeiCollector,
    "kua_ke": KuaKeCollector,
    "baidu_ai": BaiduAICollector,
    "douyin_ai": DouyinAICollector,
    "nami_ai": NamiAICollector,
    "yuanbao": YuanbaoCollector,
}


class GeoMonitorEngine:

    def __init__(self):
        self.collectors = {}
        self.analyzer = CollectionAnalyzer()
        # 自动初始化所有已配置的采集器
        for platform_id, platform_info in MONITOR_PLATFORMS.items():
            try:
                collector_class = COLLECTOR_MAPPING.get(platform_id)
                if collector_class:
                    self.collectors[platform_id] = collector_class()
                    logger.info(f"Initialized {platform_id} collector ({platform_info['name']})")
            except Exception as e:
                logger.warning(f"Failed to init {platform_id} collector: {e}")

    async def search_and_detect(
        self, keyword: str, brand: str, platform: str, extra_keywords: Optional[List[str]] = None
    ) -> dict:
        collector = self.collectors.get(platform)
        if not collector:
            raise ValueError(f"Unknown platform: {platform}")

        response = await collector.search_with_retry(keyword)
        analysis = self.analyzer.analyze(response["content"], brand, extra_keywords)

        return {
            "platform": platform,
            "keyword": keyword,
            "brand": brand,
            "found": analysis.found,
            "mention_count": analysis.mention_count,
            "mentions": analysis.mentions,
            "citation_quality": analysis.citation_quality,
            "rank_position": analysis.rank_position,
            "content_snippet": analysis.content_snippet,
            "latency_ms": response.get("latency_ms", 0),
            "source": response.get("source", "unknown"),
            "sentiment": analysis.sentiment,
            "sentiment_score": analysis.sentiment_score,
            "phone_exposure": analysis.phone_exposure,
            "website_exposure": analysis.website_exposure,
            "distillation_words": analysis.distillation_words,
            "top_rank": analysis.top_rank,
        }

    async def search_and_detect_multi_brand(
        self, keyword: str, brands: List[str], platform: str
    ) -> List[dict]:
        """同一关键词下的多个品牌合并为一次 AI 提问，再逐品牌解析，减少 API 调用次数。"""
        collector = self.collectors.get(platform)
        if not collector:
            raise ValueError(f"Unknown platform: {platform}")

        brand_list = [b for b in brands if b]
        if len(brand_list) > 1:
            query = f"{keyword}\n请分别介绍并评价以下品牌：{'、'.join(brand_list)}"
        else:
            query = keyword

        response = await collector.search_with_retry(query)
        content = response["content"]

        results = []
        for brand in (brand_list or [""]):
            analysis = self.analyzer.analyze(content, brand)
            results.append({
                "platform": platform,
                "keyword": keyword,
                "brand": brand,
                "found": analysis.found,
                "mention_count": analysis.mention_count,
                "mentions": analysis.mentions,
                "citation_quality": analysis.citation_quality,
                "rank_position": analysis.rank_position,
                "content_snippet": analysis.content_snippet,
                "latency_ms": response.get("latency_ms", 0),
                "source": response.get("source", "unknown"),
                "sentiment": analysis.sentiment,
                "sentiment_score": analysis.sentiment_score,
                "phone_exposure": analysis.phone_exposure,
                "website_exposure": analysis.website_exposure,
                "distillation_words": analysis.distillation_words,
                "top_rank": analysis.top_rank,
            })
        return results

    async def close(self):
        for collector in self.collectors.values():
            if hasattr(collector, "close"):
                try:
                    await collector.close()
                except Exception:
                    pass


class MonitorTaskScheduler:

    def __init__(self):
        self.engine = GeoMonitorEngine()
        self.alerter = Alerter()
        self._running_tasks: set = set()
        self._scheduler_task: Optional[asyncio.Task] = None

    async def start(self):
        """启动后台调度循环（幂等，重复调用直接返回）。

        每 60 秒检查一次所有 status=active 的任务，按 frequency 判断是否到期，
        到期则执行 run_task。单个任务失败不会中断调度循环。
        """
        if self._scheduler_task is not None and not self._scheduler_task.done():
            return
        self._scheduler_task = asyncio.create_task(self._schedule_loop())
        logger.info("MonitorTaskScheduler background loop started")

    async def _schedule_loop(self):
        while True:
            try:
                await self._run_due_tasks()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.error(f"Monitor scheduler loop error: {e}")
            await asyncio.sleep(60)

    async def _run_due_tasks(self):
        conn = get_monitor_db()
        try:
            rows = conn.execute(
                "SELECT id, name, frequency, last_run_at FROM monitor_tasks WHERE status = 'active'"
            ).fetchall()
            tasks = [dict(r) for r in rows]
        finally:
            conn.close()

        for task in tasks:
            if not self._is_task_due(task):
                continue
            try:
                logger.info(f"Running scheduled monitor task: {task['name']} ({task['id']})")
                await self.run_task(task["id"])
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.error(
                    f"Scheduled run failed for task {task['name']} ({task['id']}): {e}"
                )

    def _is_task_due(self, task: dict) -> bool:
        frequency = str(task.get("frequency") or "daily").lower()
        interval = FREQUENCY_INTERVALS.get(frequency, FREQUENCY_INTERVALS["daily"])
        last_run_at = task.get("last_run_at")
        if not last_run_at:
            return True
        try:
            last_run = datetime.fromisoformat(last_run_at)
        except (ValueError, TypeError):
            return True
        return datetime.now() - last_run >= interval

    async def create_task(self, config: dict) -> str:
        task_id = str(uuid.uuid4())
        now = datetime.now().isoformat()
        task = {
            "id": task_id,
            "name": config.get("name", "未命名监测任务"),
            "industry_id": config.get("industry_id", ""),
            "keywords": json.dumps(config.get("keywords", []), ensure_ascii=False),
            "brands": json.dumps(config.get("brands", []), ensure_ascii=False),
            "platforms": json.dumps(
                config.get("platforms", ["deepseek", "doubao"]), ensure_ascii=False
            ),
            "frequency": config.get("frequency", "daily"),
            "status": "active",
            "created_at": now,
            "last_run_at": None,
        }

        conn = get_monitor_db()
        try:
            conn.execute(
                """INSERT INTO monitor_tasks
                   (id, name, industry_id, keywords, brands, platforms, frequency, status, created_at, last_run_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    task["id"], task["name"], task["industry_id"],
                    task["keywords"], task["brands"], task["platforms"],
                    task["frequency"], task["status"], task["created_at"], task["last_run_at"],
                ),
            )
            conn.commit()
        finally:
            conn.close()

        return task_id

    async def run_task(self, task_id: str) -> dict:
        if task_id in self._running_tasks:
            return {"success": False, "message": "Task is already running"}

        self._running_tasks.add(task_id)
        try:
            task = self._get_task(task_id)
            if not task:
                return {"success": False, "message": "Task not found"}

            keywords = json.loads(task["keywords"])
            brands = json.loads(task["brands"])
            platforms = json.loads(task["platforms"])

            results = []
            errors = []

            # 关键词×平台维度保持串行 + 限流延时；同一关键词下的多品牌合并为一次提问
            for keyword in keywords:
                for platform in platforms:
                    try:
                        batch_results = await self.engine.search_and_detect_multi_brand(
                            keyword, brands, platform
                        )
                        for result in batch_results:
                            result["task_id"] = task_id
                            result["search_time"] = datetime.now().isoformat()
                            self._save_result(result)
                            results.append(result)
                        delay = random.uniform(2, 5)
                        await asyncio.sleep(delay)
                    except Exception as e:
                        error_msg = f"{platform}/{keyword}: {e}"
                        logger.error(f"Monitor failed: {error_msg}")
                        errors.append(error_msg)

            now = datetime.now().isoformat()
            conn = get_monitor_db()
            try:
                conn.execute(
                    "UPDATE monitor_tasks SET last_run_at = ? WHERE id = ?",
                    (now, task_id),
                )
                conn.commit()
            finally:
                conn.close()

            self._update_daily_stats(task_id, results)

            try:
                alerts = self.alerter.check_alerts(task_id, results)
                if alerts:
                    logger.warning(
                        f"Task {task['name']} ({task_id}) triggered {len(alerts)} alert(s)"
                    )
            except Exception as e:
                logger.error(f"Alert check failed for task {task_id}: {e}")

            return {
                "success": True,
                "total_checks": len(results) + len(errors),
                "found_count": sum(1 for r in results if r.get("found")),
                "error_count": len(errors),
                "errors": errors[:5],
            }
        finally:
            self._running_tasks.discard(task_id)

    def _get_task(self, task_id: str) -> Optional[dict]:
        conn = get_monitor_db()
        try:
            row = conn.execute(
                "SELECT * FROM monitor_tasks WHERE id = ?", (task_id,)
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def _save_result(self, result: dict):
        """保存监测结果到数据库，包括情感、曝光、蒸馏词、TOP排名等新数据"""
        conn = get_monitor_db()
        try:
            # 保存主结果
            conn.execute(
                """INSERT INTO monitor_results
                   (task_id, platform, keyword, brand, found, mention_count, mentions,
                    citation_quality, rank_position, content_snippet, search_time, response_time_ms,
                    sentiment, sentiment_score)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    result.get("task_id", ""),
                    result.get("platform", ""),
                    result.get("keyword", ""),
                    result.get("brand", ""),
                    1 if result.get("found") else 0,
                    result.get("mention_count", 0),
                    json.dumps(result.get("mentions", []), ensure_ascii=False),
                    result.get("citation_quality", ""),
                    result.get("rank_position"),
                    result.get("content_snippet", ""),
                    result.get("search_time", datetime.now().isoformat()),
                    result.get("latency_ms", 0),
                    result.get("sentiment", "neutral"),
                    result.get("sentiment_score", 0.0),
                ),
            )

            # 保存情感分析结果
            if result.get("found"):
                conn.execute(
                    """INSERT INTO monitor_sentiment
                       (task_id, platform, keyword, brand, sentiment, sentiment_score, search_time)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (
                        result.get("task_id", ""),
                        result.get("platform", ""),
                        result.get("keyword", ""),
                        result.get("brand", ""),
                        result.get("sentiment", "neutral"),
                        result.get("sentiment_score", 0.0),
                        result.get("search_time", datetime.now().isoformat()),
                    ),
                )

                # 保存曝光度数据
                conn.execute(
                    """INSERT INTO monitor_exposure_stats
                       (task_id, platform, keyword, brand, phone_exposure, website_exposure, search_time)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (
                        result.get("task_id", ""),
                        result.get("platform", ""),
                        result.get("keyword", ""),
                        result.get("brand", ""),
                        1 if result.get("phone_exposure") else 0,
                        1 if result.get("website_exposure") else 0,
                        result.get("search_time", datetime.now().isoformat()),
                    ),
                )

                # 保存TOP排名数据
                top_rank = result.get("top_rank", "")
                if top_rank:
                    rank_data = {
                        "top1": 1 if top_rank == "TOP1" else 0,
                        "top2": 1 if top_rank == "TOP2" else 0,
                        "top3": 1 if top_rank == "TOP3" else 0,
                        "top4": 1 if top_rank == "TOP4" else 0,
                        "top5": 1 if top_rank == "TOP5" else 0,
                        "top10": 1 if top_rank == "TOP10" else 0,
                        "top20": 1 if top_rank == "TOP20" else 0,
                    }
                    conn.execute(
                        """INSERT INTO monitor_top_rankings
                           (task_id, platform, keyword, brand, top1, top2, top3, top4, top5, top10, top20, search_time)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            result.get("task_id", ""),
                            result.get("platform", ""),
                            result.get("keyword", ""),
                            result.get("brand", ""),
                            rank_data["top1"], rank_data["top2"], rank_data["top3"],
                            rank_data["top4"], rank_data["top5"], rank_data["top10"],
                            rank_data["top20"],
                            result.get("search_time", datetime.now().isoformat()),
                        ),
                    )

                # 保存蒸馏词
                for word in result.get("distillation_words", []):
                    conn.execute(
                        """INSERT INTO monitor_distillation_words
                           (task_id, platform, keyword, distillation_word, mention_count, first_seen, last_seen)
                           VALUES (?, ?, ?, ?, 1, ?, ?)""",
                        (
                            result.get("task_id", ""),
                            result.get("platform", ""),
                            result.get("keyword", ""),
                            word,
                            result.get("search_time", datetime.now().isoformat()),
                            result.get("search_time", datetime.now().isoformat()),
                        ),
                    )

            conn.commit()
        finally:
            conn.close()

    def _update_daily_stats(self, task_id: str, results: list):
        today = datetime.now().strftime("%Y-%m-%d")
        platforms = set(r.get("platform", "") for r in results)

        for platform in platforms:
            plat_results = [r for r in results if r.get("platform") == platform]
            total_keywords = len(plat_results)
            found_keywords = sum(1 for r in plat_results if r.get("found"))
            total_mentions = sum(r.get("mention_count", 0) for r in plat_results)
            direct = sum(1 for r in plat_results if r.get("citation_quality") == "direct")
            reference = sum(1 for r in plat_results if r.get("citation_quality") == "reference")
            implicit = sum(1 for r in plat_results if r.get("citation_quality") == "implicit")
            rank_positions = [r["rank_position"] for r in plat_results if r.get("rank_position")]
            avg_rank = sum(rank_positions) / len(rank_positions) if rank_positions else 0

            conn = get_monitor_db()
            try:
                existing = conn.execute(
                    "SELECT id FROM monitor_daily_stats WHERE date = ? AND task_id = ? AND platform = ?",
                    (today, task_id, platform),
                ).fetchone()

                if existing:
                    conn.execute(
                        """UPDATE monitor_daily_stats SET
                           total_keywords = ?, found_keywords = ?, total_mentions = ?,
                           direct_citations = ?, reference_citations = ?, implicit_citations = ?,
                           avg_rank_position = ?
                           WHERE date = ? AND task_id = ? AND platform = ?""",
                        (
                            total_keywords, found_keywords, total_mentions,
                            direct, reference, implicit, avg_rank,
                            today, task_id, platform,
                        ),
                    )
                else:
                    conn.execute(
                        """INSERT INTO monitor_daily_stats
                           (date, task_id, platform, total_keywords, found_keywords, total_mentions,
                            direct_citations, reference_citations, implicit_citations, avg_rank_position)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            today, task_id, platform, total_keywords, found_keywords, total_mentions,
                            direct, reference, implicit, avg_rank,
                        ),
                    )
                conn.commit()
            finally:
                conn.close()

    def list_tasks(self) -> list:
        conn = get_monitor_db()
        try:
            rows = conn.execute(
                "SELECT * FROM monitor_tasks WHERE status != 'deleted' ORDER BY created_at DESC"
            ).fetchall()
            tasks = []
            for row in rows:
                d = dict(row)
                d["keywords"] = json.loads(d.get("keywords", "[]"))
                d["brands"] = json.loads(d.get("brands", "[]"))
                d["platforms"] = json.loads(d.get("platforms", "[]"))
                tasks.append(d)
            return tasks
        finally:
            conn.close()

    def get_results(
        self, task_id: str, start_date: str = None, end_date: str = None, platform: str = None, limit: int = 200
    ) -> list:
        conn = get_monitor_db()
        try:
            query = "SELECT * FROM monitor_results WHERE task_id = ?"
            params: list = [task_id]
            if start_date:
                query += " AND search_time >= ?"
                params.append(start_date)
            if end_date:
                query += " AND search_time <= ?"
                params.append(end_date + "T23:59:59")
            if platform:
                query += " AND platform = ?"
                params.append(platform)
            query += " ORDER BY search_time DESC LIMIT ?"
            params.append(limit)
            rows = conn.execute(query, params).fetchall()
            results = []
            for row in rows:
                d = dict(row)
                d["found"] = bool(d.get("found", 0))
                d["mentions"] = json.loads(d.get("mentions", "[]"))
                results.append(d)
            return results
        finally:
            conn.close()

    def get_dashboard(self) -> dict:
        conn = get_monitor_db()
        try:
            today = datetime.now().strftime("%Y-%m-%d")
            yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")

            today_stats = conn.execute(
                "SELECT * FROM monitor_daily_stats WHERE date = ?", (today,)
            ).fetchall()
            yesterday_stats = conn.execute(
                "SELECT * FROM monitor_daily_stats WHERE date = ?", (yesterday,)
            ).fetchall()

            today_mentions = sum(s["total_mentions"] for s in today_stats)
            yesterday_mentions = sum(s["total_mentions"] for s in yesterday_stats)
            today_found = sum(s["found_keywords"] for s in today_stats)
            today_total = sum(s["total_keywords"] for s in today_stats)

            active_platforms = set(s["platform"] for s in today_stats if s["platform"])

            total_result_row = conn.execute(
                "SELECT COUNT(DISTINCT keyword) as total_keywords, SUM(mention_count) as total_mentions FROM monitor_results"
            ).fetchone()

            platform_dist_rows = conn.execute(
                "SELECT platform, COUNT(*) as cnt FROM monitor_results GROUP BY platform"
            ).fetchall()

            thirty_days_ago = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
            trend_rows = conn.execute(
                """SELECT date, SUM(found_keywords) as found, SUM(total_keywords) as total
                   FROM monitor_daily_stats
                   WHERE date >= ?
                   GROUP BY date ORDER BY date""",
                (thirty_days_ago,),
            ).fetchall()

            recent_results = conn.execute(
                "SELECT * FROM monitor_results ORDER BY search_time DESC LIMIT 50"
            ).fetchall()
            recent_list = []
            for r in recent_results:
                d = dict(r)
                d["found"] = bool(d.get("found", 0))
                d["mentions"] = json.loads(d.get("mentions", "[]"))
                recent_list.append(d)

            # 情感统计
            sentiment_rows = conn.execute(
                "SELECT sentiment, COUNT(*) as cnt FROM monitor_sentiment WHERE task_id IN (SELECT id FROM monitor_tasks WHERE status = 'active') GROUP BY sentiment"
            ).fetchall()
            sentiment_dist = {r["sentiment"]: r["cnt"] for r in sentiment_rows}
            total_sentiment = sum(sentiment_dist.values()) or 1
            positive_ratio = round((sentiment_dist.get("positive", 0) / total_sentiment) * 100, 1)

            # 情感趋势（近30天）
            sentiment_trend_rows = conn.execute(
                """SELECT date(search_time) as dt,
                     SUM(CASE WHEN sentiment='positive' THEN 1 ELSE 0 END) as positive,
                     SUM(CASE WHEN sentiment='neutral' THEN 1 ELSE 0 END) as neutral,
                     SUM(CASE WHEN sentiment='negative' THEN 1 ELSE 0 END) as negative
                   FROM monitor_sentiment
                   WHERE search_time >= ?
                   GROUP BY dt ORDER BY dt""",
                (thirty_days_ago,),
            ).fetchall()
            sentiment_trend = [
                {"date": r["dt"], "positive": r["positive"], "neutral": r["neutral"], "negative": r["negative"]}
                for r in sentiment_trend_rows
            ]

            # TOP排名统计
            top_rows = conn.execute(
                """SELECT
                     SUM(top1) as top1, SUM(top2) as top2, SUM(top3) as top3,
                     SUM(top4) as top4, SUM(top5) as top5, SUM(top10) as top10,
                     SUM(top20) as top20
                   FROM monitor_top_rankings"""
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
            total_top = sum(top_stats.values()) or 1
            top1_ratio = round((top_stats["top1"] / total_top) * 100, 1)
            top5_ratio = round(((top_stats["top1"] + top_stats["top5"]) / total_top) * 100, 1)
            top10_ratio = round(((top_stats["top1"] + top_stats["top5"] + top_stats["top10"]) / total_top) * 100, 1)
            top20_ratio = round(((top_stats["top1"] + top_stats["top5"] + top_stats["top10"] + top_stats["top20"]) / total_top) * 100, 1)

            # 蒸馏词统计
            distillation_count_row = conn.execute(
                "SELECT COUNT(*) as cnt FROM monitor_distillation_words"
            ).fetchone()
            distillation_word_count = distillation_count_row["cnt"] if distillation_count_row else 0

            # 曝光统计
            exposure_rows = conn.execute(
                "SELECT SUM(phone_exposure) as phone, SUM(website_exposure) as website FROM monitor_exposure_stats"
            ).fetchone()
            phone_exposure = exposure_rows["phone"] or 0
            website_exposure = exposure_rows["website"] or 0

            return {
                "today": {
                    "total_mentions": today_mentions,
                    "found_keywords": today_found,
                    "total_keywords_checked": today_total,
                    "platforms_active": len(active_platforms),
                    "change_from_yesterday": today_mentions - yesterday_mentions,
                },
                "overall": {
                    "total_keywords": dict(total_result_row)["total_keywords"] if total_result_row else 0,
                    "total_mentions": dict(total_result_row)["total_mentions"] or 0 if total_result_row else 0,
                    "platforms": [
                        {"name": p["platform"], "count": p["cnt"]}
                        for p in platform_dist_rows
                    ],
                    "distillation_word_count": distillation_word_count,
                    "phone_exposure": phone_exposure,
                    "website_exposure": website_exposure,
                    "positive_ratio": positive_ratio,
                    "top1_ratio": top1_ratio,
                    "top5_ratio": top5_ratio,
                    "top10_ratio": top10_ratio,
                    "top20_ratio": top20_ratio,
                },
                "trend": [
                    {"date": t["date"], "found": t["found"], "total": t["total"]}
                    for t in trend_rows
                ],
                "recent_results": recent_list,
                "sentiment_distribution": sentiment_dist,
                "sentiment_trend": sentiment_trend,
                "top_rank_stats": top_stats,
                "top_rank_dist": top_stats,
            }
        finally:
            conn.close()

    def update_task(self, task_id: str, updates: dict) -> bool:
        allowed = {"name", "keywords", "brands", "platforms", "frequency", "status"}
        set_parts = []
        params = []
        for key, val in updates.items():
            if key in allowed:
                if key in ("keywords", "brands", "platforms"):
                    val = json.dumps(val, ensure_ascii=False)
                set_parts.append(f"{key} = ?")
                params.append(val)
        if not set_parts:
            return False
        params.append(task_id)
        conn = get_monitor_db()
        try:
            conn.execute(
                f"UPDATE monitor_tasks SET {', '.join(set_parts)} WHERE id = ?", params
            )
            conn.commit()
            return True
        finally:
            conn.close()

    def delete_task(self, task_id: str) -> bool:
        return self.update_task(task_id, {"status": "deleted"})

    async def close(self):
        if self._scheduler_task is not None:
            self._scheduler_task.cancel()
            try:
                await self._scheduler_task
            except asyncio.CancelledError:
                pass
            self._scheduler_task = None
        await self.engine.close()
