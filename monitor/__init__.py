import os
import json
import sqlite3
from pathlib import Path
from datetime import datetime
from config.settings import BASE_DIR, DATA_DIR

MONITOR_DB_PATH = DATA_DIR / "monitor.db"

MONITOR_PLATFORMS = {
    "deepseek": {"name": "DeepSeek", "type": "api", "icon": "🤖"},
    "doubao": {"name": "豆包", "type": "playwright", "icon": "🫧"},
    "wenxin": {"name": "文心一言", "type": "playwright", "icon": "🔵"},
    "qianwen": {"name": "千问", "type": "api", "icon": "🟣"},
    "kimi": {"name": "Kimi", "type": "playwright", "icon": "🌙"},
    "xunfei": {"name": "讯飞星火", "type": "api", "icon": "🔥"},
    "kua_ke": {"name": "夸克AI", "type": "playwright", "icon": "⚡"},
    "baidu_ai": {"name": "百度AI", "type": "api", "icon": "🔴"},
    "douyin_ai": {"name": "抖音AI", "type": "playwright", "icon": "🎵"},
    "nami_ai": {"name": "纳米AI", "type": "playwright", "icon": "💎"},
    "yuanbao": {"name": "腾讯元宝", "type": "playwright", "icon": "🟡"},
}

MONITOR_DIR = BASE_DIR / "monitor"
COLLECTORS_DIR = MONITOR_DIR / "collectors"
COOKIES_DIR = DATA_DIR / "cookies"


def get_monitor_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(MONITOR_DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_monitor_db():
    conn = get_monitor_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS monitor_tasks (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            industry_id TEXT DEFAULT '',
            keywords TEXT NOT NULL DEFAULT '[]',
            brands TEXT NOT NULL DEFAULT '[]',
            platforms TEXT NOT NULL DEFAULT '["deepseek","doubao"]',
            frequency TEXT NOT NULL DEFAULT 'daily',
            status TEXT NOT NULL DEFAULT 'active',
            created_at TEXT NOT NULL,
            last_run_at TEXT DEFAULT NULL
        );

        CREATE TABLE IF NOT EXISTS monitor_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id TEXT NOT NULL,
            platform TEXT NOT NULL,
            keyword TEXT NOT NULL,
            brand TEXT NOT NULL,
            found INTEGER NOT NULL DEFAULT 0,
            mention_count INTEGER NOT NULL DEFAULT 0,
            mentions TEXT NOT NULL DEFAULT '[]',
            citation_quality TEXT NOT NULL DEFAULT '',
            rank_position INTEGER DEFAULT NULL,
            content_snippet TEXT DEFAULT '',
            search_time TEXT NOT NULL,
            response_time_ms INTEGER DEFAULT 0,
            sentiment TEXT DEFAULT 'neutral',
            sentiment_score REAL DEFAULT 0.0,
            FOREIGN KEY (task_id) REFERENCES monitor_tasks(id)
        );

        CREATE TABLE IF NOT EXISTS monitor_daily_stats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            task_id TEXT NOT NULL,
            platform TEXT NOT NULL DEFAULT '',
            total_keywords INTEGER NOT NULL DEFAULT 0,
            found_keywords INTEGER NOT NULL DEFAULT 0,
            total_mentions INTEGER NOT NULL DEFAULT 0,
            direct_citations INTEGER NOT NULL DEFAULT 0,
            reference_citations INTEGER NOT NULL DEFAULT 0,
            implicit_citations INTEGER NOT NULL DEFAULT 0,
            avg_rank_position REAL DEFAULT 0,
            FOREIGN KEY (task_id) REFERENCES monitor_tasks(id)
        );

        CREATE INDEX IF NOT EXISTS idx_results_task ON monitor_results(task_id);
        CREATE INDEX IF NOT EXISTS idx_results_platform ON monitor_results(platform);
        CREATE INDEX IF NOT EXISTS idx_results_time ON monitor_results(search_time);
        CREATE INDEX IF NOT EXISTS idx_stats_date ON monitor_daily_stats(date);
        CREATE INDEX IF NOT EXISTS idx_stats_task_date ON monitor_daily_stats(task_id, date);

        CREATE TABLE IF NOT EXISTS monitor_alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id TEXT NOT NULL,
            alert_type TEXT NOT NULL DEFAULT 'collection_drop',
            message TEXT NOT NULL DEFAULT '',
            data TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            is_read INTEGER NOT NULL DEFAULT 0
        );

        -- 蒸馏词追踪（AI描述品牌的关键短语）
        CREATE TABLE IF NOT EXISTS monitor_distillation_words (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id TEXT NOT NULL,
            platform TEXT NOT NULL,
            keyword TEXT NOT NULL,
            distillation_word TEXT NOT NULL,
            mention_count INTEGER DEFAULT 0,
            first_seen TEXT NOT NULL,
            last_seen TEXT NOT NULL,
            FOREIGN KEY (task_id) REFERENCES monitor_tasks(id)
        );

        -- 曝光度追踪（电话/网址在AI回答中的出现）
        CREATE TABLE IF NOT EXISTS monitor_exposure_stats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id TEXT NOT NULL,
            platform TEXT NOT NULL,
            keyword TEXT NOT NULL,
            brand TEXT NOT NULL,
            phone_exposure INTEGER DEFAULT 0,
            website_exposure INTEGER DEFAULT 0,
            search_time TEXT NOT NULL,
            FOREIGN KEY (task_id) REFERENCES monitor_tasks(id)
        );

        -- 情感分析结果
        CREATE TABLE IF NOT EXISTS monitor_sentiment (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id TEXT NOT NULL,
            platform TEXT NOT NULL,
            keyword TEXT NOT NULL,
            brand TEXT NOT NULL,
            sentiment TEXT NOT NULL DEFAULT 'neutral',
            sentiment_score REAL DEFAULT 0.0,
            search_time TEXT NOT NULL,
            FOREIGN KEY (task_id) REFERENCES monitor_tasks(id)
        );

        -- TOP排名追踪（TOP1~TOP20）
        CREATE TABLE IF NOT EXISTS monitor_top_rankings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id TEXT NOT NULL,
            platform TEXT NOT NULL,
            keyword TEXT NOT NULL,
            brand TEXT NOT NULL,
            top1 INTEGER DEFAULT 0,
            top2 INTEGER DEFAULT 0,
            top3 INTEGER DEFAULT 0,
            top4 INTEGER DEFAULT 0,
            top5 INTEGER DEFAULT 0,
            top10 INTEGER DEFAULT 0,
            top20 INTEGER DEFAULT 0,
            search_time TEXT NOT NULL,
            FOREIGN KEY (task_id) REFERENCES monitor_tasks(id)
        );

        -- 分享签名（公开数据分享用）
        CREATE TABLE IF NOT EXISTS monitor_share_signs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id TEXT NOT NULL UNIQUE,
            sign TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (task_id) REFERENCES monitor_tasks(id)
        );

        -- 新表索引
        CREATE INDEX IF NOT EXISTS idx_distillation_task ON monitor_distillation_words(task_id);
        CREATE INDEX IF NOT EXISTS idx_distillation_platform ON monitor_distillation_words(platform);
        CREATE INDEX IF NOT EXISTS idx_exposure_task ON monitor_exposure_stats(task_id);
        CREATE INDEX IF NOT EXISTS idx_sentiment_task ON monitor_sentiment(task_id);
        CREATE INDEX IF NOT EXISTS idx_top_rank_task ON monitor_top_rankings(task_id);
        CREATE INDEX IF NOT EXISTS idx_share_sign_task ON monitor_share_signs(task_id);
    """)
    conn.commit()
    conn.close()
    _migrate_db()


def _migrate_db():
    """数据库迁移 - 为已有表添加新列（不破坏已有数据）"""
    conn = get_monitor_db()
    try:
        # 为 monitor_results 添加 sentiment/sentiment_score 列（如果不存在）
        cols = [r[1] for r in conn.execute("PRAGMA table_info(monitor_results)").fetchall()]
        if "sentiment" not in cols:
            conn.execute("ALTER TABLE monitor_results ADD COLUMN sentiment TEXT DEFAULT 'neutral'")
        if "sentiment_score" not in cols:
            conn.execute("ALTER TABLE monitor_results ADD COLUMN sentiment_score REAL DEFAULT 0.0")
        conn.commit()
    finally:
        conn.close()


init_monitor_db()
