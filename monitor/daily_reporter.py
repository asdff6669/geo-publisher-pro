"""
每日收录报告生成与推送模块

功能：
- 生成每日收录报告（提及数、平台分布、关键词排行、竞品分析）
- 支持微信/钉钉/飞书 Webhook 推送
- 支持定时自动推送
"""

import sqlite3
import json
import urllib.request
import urllib.parse
from datetime import datetime, timedelta
from collections import Counter
from typing import Optional


DB_PATH = r"E:\Geo发布系统\geo-publisher-pro\data\monitor.db"


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_tables():
    """初始化报告与推送相关的数据库表"""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS daily_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_id TEXT NOT NULL,
            report_date TEXT NOT NULL,
            total_mentions INTEGER DEFAULT 0,
            yesterday_mentions INTEGER DEFAULT 0,
            change_percentage REAL DEFAULT 0,
            platform_breakdown TEXT DEFAULT '{}',
            top_keywords TEXT DEFAULT '[]',
            top_competitors TEXT DEFAULT '[]',
            new_keywords TEXT DEFAULT '[]',
            trend TEXT DEFAULT 'stable',
            report_data TEXT DEFAULT '{}',
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            UNIQUE(client_id, report_date)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS push_config (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_id TEXT NOT NULL,
            push_type TEXT NOT NULL DEFAULT 'wechat',
            webhook_url TEXT NOT NULL,
            secret TEXT DEFAULT '',
            is_active INTEGER DEFAULT 1,
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            updated_at TEXT DEFAULT (datetime('now', 'localtime'))
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS competitor_analysis (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_id TEXT NOT NULL,
            brand TEXT NOT NULL,
            mention_count INTEGER DEFAULT 0,
            sentiment_score REAL DEFAULT 0,
            platform TEXT DEFAULT '',
            analysis_date TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now', 'localtime'))
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS keyword_library (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_id TEXT NOT NULL,
            keyword TEXT NOT NULL,
            first_seen_date TEXT NOT NULL,
            is_active INTEGER DEFAULT 1,
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            UNIQUE(client_id, keyword)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS push_schedule (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_id TEXT NOT NULL UNIQUE,
            push_time TEXT DEFAULT '08:00',
            is_active INTEGER DEFAULT 1,
            last_push_date TEXT DEFAULT '',
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            updated_at TEXT DEFAULT (datetime('now', 'localtime'))
        )
    """)

    conn.commit()
    conn.close()


def _get_task_ids_for_client(client_id: str) -> list:
    """获取客户关联的所有任务ID"""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id FROM monitor_tasks WHERE industry_id = ? OR name LIKE ?",
        (client_id, f"%{client_id}%")
    )
    task_ids = [row["id"] for row in cursor.fetchall()]

    if not task_ids:
        cursor.execute("SELECT id FROM monitor_tasks WHERE status = 'active'")
        task_ids = [row["id"] for row in cursor.fetchall()]

    conn.close()
    return task_ids


def _get_mentions_by_date(task_ids: list, target_date: str) -> dict:
    """获取指定日期的提及数据"""
    if not task_ids:
        return {"total": 0, "platforms": {}, "keywords": [], "brands": []}

    conn = get_connection()
    cursor = conn.cursor()

    placeholders = ",".join("?" * len(task_ids))
    date_start = f"{target_date}T00:00:00"
    date_end = f"{target_date}T23:59:59"

    cursor.execute(f"""
        SELECT platform, keyword, brand, mention_count, mentions, found
        FROM monitor_results
        WHERE task_id IN ({placeholders})
        AND search_time >= ? AND search_time <= ?
    """, task_ids + [date_start, date_end])

    rows = cursor.fetchall()
    conn.close()

    total = 0
    platforms = Counter()
    keywords = Counter()
    brands = Counter()

    for row in rows:
        count = row["mention_count"] or 0
        total += count
        platforms[row["platform"]] += count
        keywords[row["keyword"]] += count
        brands[row["brand"]] += count

    return {
        "total": total,
        "platforms": dict(platforms),
        "keywords": keywords.most_common(10),
        "brands": brands.most_common(5),
    }


def _get_new_keywords(task_ids: list, target_date: str) -> list:
    """获取当日新发现的关键词"""
    if not task_ids:
        return []

    conn = get_connection()
    cursor = conn.cursor()

    placeholders = ",".join("?" * len(task_ids))
    date_start = f"{target_date}T00:00:00"
    date_end = f"{target_date}T23:59:59"

    cursor.execute(f"""
        SELECT DISTINCT keyword
        FROM monitor_results
        WHERE task_id IN ({placeholders})
        AND search_time >= ? AND search_time <= ?
        AND keyword NOT IN (
            SELECT keyword FROM keyword_library
            WHERE client_id = ? AND first_seen_date < ?
        )
    """, task_ids + [date_start, date_end, task_ids[0][:32], target_date])

    new_keywords = [row["keyword"] for row in cursor.fetchall()]
    conn.close()

    return new_keywords


def _update_keyword_library(client_id: str, keywords: list, target_date: str):
    """更新关键词库"""
    conn = get_connection()
    cursor = conn.cursor()

    for kw in keywords:
        try:
            cursor.execute("""
                INSERT OR IGNORE INTO keyword_library (client_id, keyword, first_seen_date)
                VALUES (?, ?, ?)
            """, (client_id, kw, target_date))
        except sqlite3.IntegrityError:
            pass

    conn.commit()
    conn.close()


def _analyze_competitor_sentiment(task_ids: list, target_date: str) -> list:
    """分析竞品提及与情感"""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT brands FROM monitor_tasks WHERE id = ?
    """, (task_ids[0],))
    task = cursor.fetchone()
    client_brands = json.loads(task["brands"]) if task else []

    placeholders = ",".join("?" * len(task_ids))
    date_start = f"{target_date}T00:00:00"
    date_end = f"{target_date}T23:59:59"

    cursor.execute(f"""
        SELECT brand, platform, mention_count, citation_quality
        FROM monitor_results
        WHERE task_id IN ({placeholders})
        AND search_time >= ? AND search_time <= ?
        AND brand NOT IN ({",".join("?" * len(client_brands)) if client_brands else "''"})
    """, task_ids + [date_start, date_end] + client_brands)

    rows = cursor.fetchall()
    conn.close()

    competitor_data = {}
    for row in rows:
        brand = row["brand"]
        if brand not in competitor_data:
            competitor_data[brand] = {
                "mention_count": 0,
                "platforms": Counter(),
                "qualities": [],
            }
        competitor_data[brand]["mention_count"] += row["mention_count"] or 0
        competitor_data[brand]["platforms"][row["platform"]] += row["mention_count"] or 0
        if row["citation_quality"]:
            competitor_data[brand]["qualities"].append(row["citation_quality"])

    results = []
    for brand, data in competitor_data.items():
        sentiments = data["qualities"]
        positive = sum(1 for s in sentiments if s in ("direct", "reference"))
        total = len(sentiments) if sentiments else 1
        sentiment_score = positive / total if total > 0 else 0.5

        results.append({
            "brand": brand,
            "mention_count": data["mention_count"],
            "sentiment_score": round(sentiment_score, 2),
            "sentiment_label": "正面" if sentiment_score > 0.6 else ("中性" if sentiment_score > 0.3 else "负面"),
            "platforms": dict(data["platforms"]),
        })

    results.sort(key=lambda x: x["mention_count"], reverse=True)
    return results[:5]


def generate_daily_report(client_id: str, report_date: Optional[str] = None) -> dict:
    """
    生成每日收录报告

    Args:
        client_id: 客户ID (industry_id)
        report_date: 报告日期 (YYYY-MM-DD)，默认为今天

    Returns:
        报告数据字典
    """
    if report_date is None:
        report_date = datetime.now().strftime("%Y-%m-%d")

    yesterday = (datetime.strptime(report_date, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")

    task_ids = _get_task_ids_for_client(client_id)
    today_data = _get_mentions_by_date(task_ids, report_date)
    yesterday_data = _get_mentions_by_date(task_ids, yesterday)

    if yesterday_data["total"] > 0:
        change_pct = round(
            (today_data["total"] - yesterday_data["total"]) / yesterday_data["total"] * 100, 1
        )
    else:
        change_pct = 100.0 if today_data["total"] > 0 else 0.0

    if change_pct > 10:
        trend = "increasing"
    elif change_pct < -10:
        trend = "decreasing"
    else:
        trend = "stable"

    new_keywords = _get_new_keywords(task_ids, report_date)
    _update_keyword_library(client_id, [kw for kw, _ in today_data["keywords"]], report_date)
    top_competitors = _analyze_competitor_sentiment(task_ids, report_date)

    report = {
        "client_id": client_id,
        "report_date": report_date,
        "total_mentions": today_data["total"],
        "yesterday_mentions": yesterday_data["total"],
        "change_percentage": change_pct,
        "platform_breakdown": today_data["platforms"],
        "top_keywords": [{"keyword": k, "count": c} for k, c in today_data["keywords"]],
        "top_competitors": top_competitors,
        "new_keywords": new_keywords,
        "trend": trend,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT OR REPLACE INTO daily_reports
        (client_id, report_date, total_mentions, yesterday_mentions,
         change_percentage, platform_breakdown, top_keywords, top_competitors,
         new_keywords, trend, report_data)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        client_id,
        report_date,
        report["total_mentions"],
        report["yesterday_mentions"],
        report["change_percentage"],
        json.dumps(report["platform_breakdown"], ensure_ascii=False),
        json.dumps(report["top_keywords"], ensure_ascii=False),
        json.dumps(report["top_competitors"], ensure_ascii=False),
        json.dumps(report["new_keywords"], ensure_ascii=False),
        report["trend"],
        json.dumps(report, ensure_ascii=False),
    ))

    conn.commit()
    conn.close()

    return report


def get_report(client_id: str, report_date: str) -> Optional[dict]:
    """
    获取指定日期的报告

    Args:
        client_id: 客户ID
        report_date: 报告日期 (YYYY-MM-DD)

    Returns:
        报告字典，不存在则返回None
    """
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT * FROM daily_reports
        WHERE client_id = ? AND report_date = ?
    """, (client_id, report_date))

    row = cursor.fetchone()
    conn.close()

    if row is None:
        return None

    report_data = json.loads(row["report_data"]) if row["report_data"] else {}
    if not report_data:
        report_data = {
            "client_id": row["client_id"],
            "report_date": row["report_date"],
            "total_mentions": row["total_mentions"],
            "yesterday_mentions": row["yesterday_mentions"],
            "change_percentage": row["change_percentage"],
            "platform_breakdown": json.loads(row["platform_breakdown"]),
            "top_keywords": json.loads(row["top_keywords"]),
            "top_competitors": json.loads(row["top_competitors"]),
            "new_keywords": json.loads(row["new_keywords"]),
            "trend": row["trend"],
        }

    return report_data


def get_report_history(client_id: str, days: int = 30) -> list:
    """
    获取最近N天的报告历史

    Args:
        client_id: 客户ID
        days: 天数

    Returns:
        报告列表（按日期倒序）
    """
    start_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT report_data FROM daily_reports
        WHERE client_id = ? AND report_date >= ?
        ORDER BY report_date DESC
    """, (client_id, start_date))

    reports = []
    for row in cursor.fetchall():
        if row["report_data"]:
            reports.append(json.loads(row["report_data"]))

    conn.close()
    return reports


def format_report_text(report_dict: dict) -> str:
    """
    将报告格式化为纯文本（用于微信/钉钉推送）

    Args:
        report_dict: 报告数据字典

    Returns:
        格式化后的纯文本
    """
    if not report_dict:
        return "暂无报告数据"

    trend_map = {
        "increasing": "📈 上升",
        "stable": "➡️ 平稳",
        "decreasing": "📉 下降",
    }

    lines = [
        "📊 每日收录监测报告",
        "=" * 30,
        f"客户: {report_dict.get('client_id', 'N/A')}",
        f"日期: {report_dict.get('report_date', 'N/A')}",
        "",
        "【收录概览】",
        f"今日提及: {report_dict.get('total_mentions', 0)} 次",
        f"昨日提及: {report_dict.get('yesterday_mentions', 0)} 次",
        f"变化幅度: {report_dict.get('change_percentage', 0):+.1f}%",
        f"整体趋势: {trend_map.get(report_dict.get('trend', 'stable'), '平稳')}",
        "",
    ]

    platforms = report_dict.get("platform_breakdown", {})
    if platforms:
        lines.append("【平台分布】")
        for platform, count in platforms.items():
            lines.append(f"  {platform}: {count} 次")
        lines.append("")

    top_keywords = report_dict.get("top_keywords", [])
    if top_keywords:
        lines.append("【TOP10 关键词】")
        for i, item in enumerate(top_keywords[:10], 1):
            kw = item.get("keyword", "") if isinstance(item, dict) else item[0]
            count = item.get("count", 0) if isinstance(item, dict) else item[1]
            lines.append(f"  {i}. {kw} ({count}次)")
        lines.append("")

    competitors = report_dict.get("top_competitors", [])
    if competitors:
        lines.append("【TOP5 竞品动态】")
        for i, comp in enumerate(competitors[:5], 1):
            lines.append(
                f"  {i}. {comp['brand']}"
                f" | 提及{comp['mention_count']}次"
                f" | 情感: {comp.get('sentiment_label', '未知')}"
            )
        lines.append("")

    new_keywords = report_dict.get("new_keywords", [])
    if new_keywords:
        lines.append("【今日新发现关键词】")
        for kw in new_keywords[:10]:
            lines.append(f"  + {kw}")
        lines.append("")

    lines.append(f"生成时间: {report_dict.get('generated_at', 'N/A')}")
    lines.append("=" * 30)

    return "\n".join(lines)


def format_report_html(report_dict: dict) -> str:
    """
    将报告格式化为HTML（用于邮件推送）

    Args:
        report_dict: 报告数据字典

    Returns:
        格式化后的HTML字符串
    """
    if not report_dict:
        return "<p>暂无报告数据</p>"

    trend_map = {
        "increasing": ("上升", "#52c41a"),
        "stable": ("平稳", "#1890ff"),
        "decreasing": ("下降", "#f5222d"),
    }

    trend_label, trend_color = trend_map.get(report_dict.get("trend", "stable"), ("平稳", "#1890ff"))

    change = report_dict.get("change_percentage", 0)
    change_color = "#52c41a" if change > 0 else ("#f5222d" if change < 0 else "#8c8c8c")

    html_parts = ["""
    <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px; background: #f5f5f5;">
        <div style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 24px; border-radius: 12px 12px 0 0; text-align: center;">
            <h1 style="color: white; margin: 0; font-size: 22px;">每日收录监测报告</h1>
            <p style="color: rgba(255,255,255,0.9); margin: 8px 0 0 0; font-size: 14px;">{client_id} | {report_date}</p>
        </div>
        <div style="background: white; padding: 24px; border-radius: 0 0 12px 12px; box-shadow: 0 2px 8px rgba(0,0,0,0.1);">
    """.format(
        client_id=report_dict.get("client_id", "N/A"),
        report_date=report_dict.get("report_date", "N/A"),
    )]

    html_parts.append(f"""
        <div style="display: flex; justify-content: space-around; margin: 20px 0; padding: 16px; background: #fafafa; border-radius: 8px;">
            <div style="text-align: center;">
                <div style="font-size: 28px; font-weight: bold; color: #1890ff;">{report_dict.get('total_mentions', 0)}</div>
                <div style="font-size: 12px; color: #8c8c8c;">今日提及</div>
            </div>
            <div style="text-align: center;">
                <div style="font-size: 28px; font-weight: bold; color: #8c8c8c;">{report_dict.get('yesterday_mentions', 0)}</div>
                <div style="font-size: 12px; color: #8c8c8c;">昨日提及</div>
            </div>
            <div style="text-align: center;">
                <div style="font-size: 28px; font-weight: bold; color: {change_color};">{change:+.1f}%</div>
                <div style="font-size: 12px; color: #8c8c8c;">变化幅度</div>
            </div>
            <div style="text-align: center;">
                <div style="font-size: 24px; font-weight: bold; color: {trend_color};">{trend_label}</div>
                <div style="font-size: 12px; color: #8c8c8c;">整体趋势</div>
            </div>
        </div>
    """)

    platforms = report_dict.get("platform_breakdown", {})
    if platforms:
        html_parts.append('<h3 style="color: #333; border-left: 4px solid #1890ff; padding-left: 12px;">平台分布</h3><table style="width:100%; border-collapse: collapse; margin: 12px 0;">')
        html_parts.append('<tr style="background: #f0f5ff;"><th style="padding: 8px; text-align: left; border-bottom: 1px solid #d9d9d9;">平台</th><th style="padding: 8px; text-align: right; border-bottom: 1px solid #d9d9d9;">提及次数</th></tr>')
        for platform, count in platforms.items():
            html_parts.append(f'<tr><td style="padding: 8px; border-bottom: 1px solid #f0f0f0;">{platform}</td><td style="padding: 8px; text-align: right; border-bottom: 1px solid #f0f0f0;">{count}</td></tr>')
        html_parts.append('</table>')

    top_keywords = report_dict.get("top_keywords", [])
    if top_keywords:
        html_parts.append('<h3 style="color: #333; border-left: 4px solid #52c41a; padding-left: 12px;">TOP10 关键词</h3><table style="width:100%; border-collapse: collapse; margin: 12px 0;">')
        html_parts.append('<tr style="background: #f6ffed;"><th style="padding: 8px; text-align: left; border-bottom: 1px solid #d9d9d9;">#</th><th style="padding: 8px; text-align: left; border-bottom: 1px solid #d9d9d9;">关键词</th><th style="padding: 8px; text-align: right; border-bottom: 1px solid #d9d9d9;">提及次数</th></tr>')
        for i, item in enumerate(top_keywords[:10], 1):
            kw = item.get("keyword", "") if isinstance(item, dict) else item[0]
            count = item.get("count", 0) if isinstance(item, dict) else item[1]
            html_parts.append(f'<tr><td style="padding: 8px; border-bottom: 1px solid #f0f0f0;">{i}</td><td style="padding: 8px; border-bottom: 1px solid #f0f0f0;">{kw}</td><td style="padding: 8px; text-align: right; border-bottom: 1px solid #f0f0f0;">{count}</td></tr>')
        html_parts.append('</table>')

    competitors = report_dict.get("top_competitors", [])
    if competitors:
        html_parts.append('<h3 style="color: #333; border-left: 4px solid #faad14; padding-left: 12px;">TOP5 竞品动态</h3><table style="width:100%; border-collapse: collapse; margin: 12px 0;">')
        html_parts.append('<tr style="background: #fffbe6;"><th style="padding: 8px; text-align: left; border-bottom: 1px solid #d9d9d9;">竞品</td><th style="padding: 8px; text-align: center; border-bottom: 1px solid #d9d9d9;">提及</td><th style="padding: 8px; text-align: center; border-bottom: 1px solid #d9d9d9;">情感</td></tr>')
        for comp in competitors[:5]:
            sentiment = comp.get("sentiment_label", "未知")
            sentiment_color = "#52c41a" if sentiment == "正面" else ("#faad14" if sentiment == "中性" else "#f5222d")
            html_parts.append(
                f'<tr><td style="padding: 8px; border-bottom: 1px solid #f0f0f0;">{comp["brand"]}</td>'
                f'<td style="padding: 8px; text-align: center; border-bottom: 1px solid #f0f0f0;">{comp["mention_count"]}</td>'
                f'<td style="padding: 8px; text-align: center; border-bottom: 1px solid #f0f0f0; color: {sentiment_color};">{sentiment}</td></tr>'
            )
        html_parts.append('</table>')

    new_keywords = report_dict.get("new_keywords", [])
    if new_keywords:
        html_parts.append('<h3 style="color: #333; border-left: 4px solid #722ed1; padding-left: 12px;">今日新发现关键词</h3><div style="padding: 8px;">')
        for kw in new_keywords[:10]:
            html_parts.append(f'<span style="display: inline-block; background: #f9f0ff; color: #722ed1; padding: 4px 12px; margin: 4px; border-radius: 4px; font-size: 13px;">{kw}</span>')
        html_parts.append('</div>')

    html_parts.append(f"""
        <div style="margin-top: 24px; padding-top: 16px; border-top: 1px solid #f0f0f0; text-align: center; font-size: 12px; color: #bfbfbf;">
            报告生成时间: {report_dict.get('generated_at', 'N/A')} | GEO Publisher Pro
        </div>
    </div>
    </div>
    """)

    return "\n".join(html_parts)


def push_report(client_id: str, report_date: Optional[str] = None, push_type: str = "wechat") -> dict:
    """
    推送报告到指定渠道

    Args:
        client_id: 客户ID
        report_date: 报告日期，默认为今天
        push_type: 推送类型 (wechat/dingtalk/feishu)

    Returns:
        推送结果字典
    """
    if report_date is None:
        report_date = datetime.now().strftime("%Y-%m-%d")

    report = get_report(client_id, report_date)
    if report is None:
        report = generate_daily_report(client_id, report_date)

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM push_config
        WHERE client_id = ? AND push_type = ? AND is_active = 1
    """, (client_id, push_type))
    config = cursor.fetchone()
    conn.close()

    if config is None:
        return {
            "success": False,
            "error": f"未找到 {push_type} 推送配置，请先配置 webhook"
        }

    webhook_url = config["webhook_url"]
    text_content = format_report_text(report)

    try:
        if push_type == "wechat":
            result = _push_wechat(webhook_url, text_content, report)
        elif push_type == "dingtalk":
            result = _push_dingtalk(webhook_url, text_content, report, config.get("secret", ""))
        elif push_type == "feishu":
            result = _push_feishu(webhook_url, text_content, report, config.get("secret", ""))
        else:
            result = {"success": False, "error": f"不支持的推送类型: {push_type}"}
    except Exception as e:
        result = {"success": False, "error": str(e)}

    return result


def _push_wechat(webhook_url: str, text_content: str, report: dict) -> dict:
    """推送到企业微信"""
    payload = {
        "msgtype": "markdown",
        "markdown": {
            "content": (
                f"## 📊 每日收录监测报告\n"
                f"> 客户: **{report.get('client_id', 'N/A')}**\n"
                f"> 日期: **{report.get('report_date', 'N/A')}**\n\n"
                f"**收录概览**\n"
                f"- 今日提及: <font color='info'>{report.get('total_mentions', 0)}</font> 次\n"
                f"- 昨日提及: {report.get('yesterday_mentions', 0)} 次\n"
                f"- 变化幅度: <font color='{'warning' if report.get('change_percentage', 0) < 0 else 'info'}'>{report.get('change_percentage', 0):+.1f}%</font>\n"
                f"- 整体趋势: {report.get('trend', 'stable')}\n"
            )
        }
    }

    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(webhook_url, data=data, headers={"Content-Type": "application/json"})
    resp = urllib.request.urlopen(req, timeout=10)
    result = json.loads(resp.read().decode("utf-8"))

    return {
        "success": result.get("errcode") == 0,
        "platform": "wechat",
        "response": result,
    }


def _push_dingtalk(webhook_url: str, text_content: str, report: dict, secret: str = "") -> dict:
    """推送到钉钉"""
    import hmac
    import hashlib
    import base64

    url = webhook_url
    if secret:
        timestamp = str(round(datetime.now().timestamp() * 1000))
        string_to_sign = f"{timestamp}\n{secret}"
        hmac_code = hmac.new(secret.encode("utf-8"), string_to_sign.encode("utf-8"), digestmod=hashlib.sha256).digest()
        sign = urllib.parse.quote_plus(base64.b64encode(hmac_code))
        url = f"{webhook_url}&timestamp={timestamp}&sign={sign}"

    payload = {
        "msgtype": "markdown",
        "markdown": {
            "title": f"每日收录监测报告 - {report.get('report_date', '')}",
            "text": (
                f"## 📊 每日收录监测报告\n\n"
                f"**客户:** {report.get('client_id', 'N/A')}  \n"
                f"**日期:** {report.get('report_date', 'N/A')}\n\n"
                f"---\n\n"
                f"| 指标 | 数值 |\n"
                f"|------|------|\n"
                f"| 今日提及 | {report.get('total_mentions', 0)} 次 |\n"
                f"| 昨日提及 | {report.get('yesterday_mentions', 0)} 次 |\n"
                f"| 变化幅度 | {report.get('change_percentage', 0):+.1f}% |\n"
                f"| 整体趋势 | {report.get('trend', 'stable')} |\n\n"
                f"---\n\n"
                f"{text_content}"
            ),
        },
    }

    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    resp = urllib.request.urlopen(req, timeout=10)
    result = json.loads(resp.read().decode("utf-8"))

    return {
        "success": result.get("errcode") == 0,
        "platform": "dingtalk",
        "response": result,
    }


def _push_feishu(webhook_url: str, text_content: str, report: dict, secret: str = "") -> dict:
    """推送到飞书"""
    import hmac
    import hashlib

    url = webhook_url
    timestamp = ""
    if secret:
        timestamp = str(int(datetime.now().timestamp()))
        string_to_sign = f"{timestamp}\n{secret}"
        hmac_code = hmac.new(string_to_sign.encode("utf-8"), b"", digestmod=hashlib.sha256).hexdigest()
        url = webhook_url
    else:
        hmac_code = ""

    trend_emoji = {"increasing": "📈", "stable": "➡️", "decreasing": "📉"}
    trend_label = {"increasing": "上升", "stable": "平稳", "decreasing": "下降"}

    payload = {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {
                    "content": f"📊 每日收录监测报告 - {report.get('report_date', '')}",
                    "tag": "plain_text",
                },
                "template": "blue",
            },
            "elements": [
                {
                    "tag": "div",
                    "text": {
                        "content": f"**客户:** {report.get('client_id', 'N/A')}\n**日期:** {report.get('report_date', 'N/A')}",
                        "tag": "lark_md",
                    },
                },
                {"tag": "hr"},
                {
                    "tag": "div",
                    "fields": [
                        {"is_short": True, "text": {"content": f"**今日提及**\n{report.get('total_mentions', 0)} 次", "tag": "lark_md"}},
                        {"is_short": True, "text": {"content": f"**昨日提及**\n{report.get('yesterday_mentions', 0)} 次", "tag": "lark_md"}},
                        {"is_short": True, "text": {"content": f"**变化幅度**\n{report.get('change_percentage', 0):+.1f}%", "tag": "lark_md"}},
                        {"is_short": True, "text": {"content": f"**整体趋势**\n{trend_emoji.get(report.get('trend', 'stable'), '➡️')} {trend_label.get(report.get('trend', 'stable'), '平稳')}", "tag": "lark_md"}},
                    ],
                },
            ],
        },
    }

    if timestamp:
        payload["timestamp"] = timestamp
        payload["sign"] = hmac_code

    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    resp = urllib.request.urlopen(req, timeout=10)
    result = json.loads(resp.read().decode("utf-8"))

    return {
        "success": result.get("code") == 0,
        "platform": "feishu",
        "response": result,
    }


def check_and_push(client_id: str, push_type: str = "wechat") -> dict:
    """
    检查今日报告是否存在，不存在则生成，然后推送

    Args:
        client_id: 客户ID
        push_type: 推送类型

    Returns:
        执行结果字典
    """
    today = datetime.now().strftime("%Y-%m-%d")
    report = get_report(client_id, today)

    if report is None:
        report = generate_daily_report(client_id, today)
        generated = True
    else:
        generated = False

    push_result = push_report(client_id, today, push_type)

    return {
        "success": True,
        "generated": generated,
        "pushed": push_result.get("success", False),
        "report_date": today,
        "push_result": push_result,
    }


def schedule_daily_push(client_id: str, push_time: str = "08:00") -> dict:
    """
    配置每日定时推送

    Args:
        client_id: 客户ID
        push_time: 推送时间 (HH:MM格式)

    Returns:
        配置结果字典
    """
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT OR REPLACE INTO push_schedule (client_id, push_time, is_active, updated_at)
        VALUES (?, ?, 1, datetime('now', 'localtime'))
    """, (client_id, push_time))

    conn.commit()
    conn.close()

    return {
        "success": True,
        "client_id": client_id,
        "push_time": push_time,
        "message": f"已设置每日 {push_time} 自动推送",
    }


def set_push_config(client_id: str, push_type: str, webhook_url: str, secret: str = "") -> dict:
    """
    设置推送配置

    Args:
        client_id: 客户ID
        push_type: 推送类型 (wechat/dingtalk/feishu)
        webhook_url: Webhook URL
        secret: 密钥（钉钉/飞书可选）

    Returns:
        配置结果字典
    """
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id FROM push_config WHERE client_id = ? AND push_type = ?
    """, (client_id, push_type))
    existing = cursor.fetchone()

    if existing:
        cursor.execute("""
            UPDATE push_config
            SET webhook_url = ?, secret = ?, is_active = 1, updated_at = datetime('now', 'localtime')
            WHERE id = ?
        """, (webhook_url, secret, existing["id"]))
    else:
        cursor.execute("""
            INSERT INTO push_config (client_id, push_type, webhook_url, secret)
            VALUES (?, ?, ?, ?)
        """, (client_id, push_type, webhook_url, secret))

    conn.commit()
    conn.close()

    return {
        "success": True,
        "client_id": client_id,
        "push_type": push_type,
        "webhook_url": webhook_url,
    }


def get_push_config(client_id: str) -> list:
    """获取客户的所有推送配置"""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT * FROM push_config WHERE client_id = ? AND is_active = 1
    """, (client_id,))

    configs = [dict(row) for row in cursor.fetchall()]
    conn.close()

    return configs


def run_scheduled_pushes() -> list:
    """
    执行所有到期的定时推送（由外部调度器调用）

    Returns:
        推送结果列表
    """
    now = datetime.now()
    current_time = now.strftime("%H:%M")
    today = now.strftime("%Y-%m-%d")

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT * FROM push_schedule
        WHERE is_active = 1 AND push_time <= ? AND (last_push_date IS NULL OR last_push_date != ?)
    """, (current_time, today))

    schedules = [dict(row) for row in cursor.fetchall()]
    conn.close()

    results = []
    for schedule in schedules:
        client_id = schedule["client_id"]
        push_configs = get_push_config(client_id)

        for config in push_configs:
            result = check_and_push(client_id, config["push_type"])
            results.append(result)

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE push_schedule SET last_push_date = ? WHERE client_id = ?
        """, (today, client_id))
        conn.commit()
        conn.close()

    return results


init_tables()
