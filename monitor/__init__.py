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
    """)
    conn.commit()
    conn.close()


init_monitor_db()
