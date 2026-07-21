import logging
import json
from datetime import datetime, timedelta
from monitor import get_monitor_db

logger = logging.getLogger(__name__)


class Alerter:

    def check_alerts(self, task_id: str, results: list) -> list:
        alerts = []
        conn = get_monitor_db()
        try:
            task_row = conn.execute(
                "SELECT name, brands FROM monitor_tasks WHERE id = ?", (task_id,)
            ).fetchone()
            task_name = task_row["name"] if task_row else task_id
            try:
                brands = json.loads(task_row["brands"]) if task_row and task_row["brands"] else []
            except (ValueError, TypeError):
                brands = []
            brand_str = "、".join(brands) if brands else "未指定品牌"

            today = datetime.now().strftime("%Y-%m-%d")
            today_stats = conn.execute(
                "SELECT platform, SUM(found_keywords) as found FROM monitor_daily_stats WHERE task_id = ? AND date = ? GROUP BY platform",
                (task_id, today),
            ).fetchall()

            for stat in today_stats:
                platform = stat["platform"]
                today_found = stat["found"]

                past_days = []
                for i in range(1, 4):
                    day = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
                    row = conn.execute(
                        "SELECT SUM(found_keywords) as found FROM monitor_daily_stats WHERE task_id = ? AND date = ? AND platform = ?",
                        (task_id, day, platform),
                    ).fetchone()
                    past_found = row["found"] if row and row["found"] else 0
                    past_days.append(past_found)

                if past_days and max(past_days) > 0:
                    avg_past = sum(past_days) / len(past_days)
                    if avg_past > 0 and today_found < avg_past * 0.5:
                        drop_pct = round((1 - today_found / avg_past) * 100, 1)
                        message = (
                            f"[{task_name}] 平台 {platform} 品牌({brand_str})收录量"
                            f"今日({today_found})较近3日均值({avg_past:.0f})下降{drop_pct}%"
                        )
                        self._save_alert(task_id, "collection_drop", message, {
                            "task_name": task_name,
                            "brands": brands,
                            "platform": platform,
                            "today_found": today_found,
                            "avg_past_3d": round(avg_past, 1),
                            "drop_pct": drop_pct,
                        })
                        alerts.append(message)
                        logger.warning(
                            f"Alert: task={task_name} ({task_id}) platform={platform} "
                            f"brands={brand_str} today_found={today_found} "
                            f"avg_past_3d={avg_past:.1f} drop={drop_pct}%"
                        )

            return alerts
        finally:
            conn.close()

    def _save_alert(self, task_id: str, alert_type: str, message: str, data: dict):
        conn = get_monitor_db()
        try:
            conn.execute(
                """INSERT INTO monitor_alerts (task_id, alert_type, message, data, created_at, is_read)
                   VALUES (?, ?, ?, ?, ?, 0)""",
                (task_id, alert_type, message, json.dumps(data, ensure_ascii=False), datetime.now().isoformat()),
            )
            conn.commit()
        finally:
            conn.close()

    def get_alerts(self, is_read: int = None, limit: int = 50) -> list:
        conn = get_monitor_db()
        try:
            query = "SELECT * FROM monitor_alerts"
            params: list = []
            if is_read is not None:
                query += " WHERE is_read = ?"
                params.append(is_read)
            query += " ORDER BY created_at DESC LIMIT ?"
            params.append(limit)
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def mark_alert_read(self, alert_id: int) -> bool:
        conn = get_monitor_db()
        try:
            conn.execute("UPDATE monitor_alerts SET is_read = 1 WHERE id = ?", (alert_id,))
            conn.commit()
            return True
        finally:
            conn.close()
