import sqlite3
from datetime import datetime

DB_PATH = r"E:\Geo发布系统\geo-publisher-pro\data\monitor.db"


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_new_tables():
    conn = get_connection()
    try:
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS keyword_library (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id INTEGER NOT NULL,
                keyword TEXT NOT NULL,
                category TEXT,
                search_volume INTEGER DEFAULT 0,
                difficulty_score REAL DEFAULT 0.0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS competitor_brands (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id INTEGER NOT NULL,
                brand_name TEXT NOT NULL,
                brand_aliases TEXT,
                industry TEXT,
                first_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS competitor_analysis (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER NOT NULL,
                client_id INTEGER NOT NULL,
                brand TEXT NOT NULL,
                keyword TEXT,
                mention_count INTEGER DEFAULT 0,
                citation_quality REAL DEFAULT 0.0,
                rank_position INTEGER DEFAULT 0,
                content_snippet TEXT,
                analyzed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS daily_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id INTEGER NOT NULL,
                report_date DATE NOT NULL,
                total_mentions INTEGER DEFAULT 0,
                new_mentions INTEGER DEFAULT 0,
                platform_distribution_json TEXT,
                top_keywords_json TEXT,
                competitor_sentiment_json TEXT,
                report_content TEXT,
                sent_via TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS push_config (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id INTEGER NOT NULL,
                push_type TEXT NOT NULL,
                push_target TEXT,
                is_active BOOLEAN DEFAULT 1,
                last_sent_at TIMESTAMP
            )
        """)

        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_keyword_library_client_id "
            "ON keyword_library(client_id)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_keyword_library_keyword "
            "ON keyword_library(keyword)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_keyword_library_category "
            "ON keyword_library(category)"
        )

        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_competitor_brands_client_id "
            "ON competitor_brands(client_id)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_competitor_brands_brand_name "
            "ON competitor_brands(brand_name)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_competitor_brands_industry "
            "ON competitor_brands(industry)"
        )

        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_competitor_analysis_task_id "
            "ON competitor_analysis(task_id)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_competitor_analysis_client_id "
            "ON competitor_analysis(client_id)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_competitor_analysis_brand "
            "ON competitor_analysis(brand)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_competitor_analysis_analyzed_at "
            "ON competitor_analysis(analyzed_at)"
        )

        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_daily_reports_client_id "
            "ON daily_reports(client_id)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_daily_reports_report_date "
            "ON daily_reports(report_date)"
        )
        cursor.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_daily_reports_client_date "
            "ON daily_reports(client_id, report_date)"
        )

        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_push_config_client_id "
            "ON push_config(client_id)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_push_config_push_type "
            "ON push_config(push_type)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_push_config_is_active "
            "ON push_config(is_active)"
        )

        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    init_new_tables()
