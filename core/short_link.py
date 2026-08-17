# -*- coding: utf-8 -*-
"""Cloudflare Worker 短链接客户端与本地 SQLite 账本。"""
import argparse
import hashlib
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Tuple

import requests

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "short_links.db"


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS short_links (
          short_id        TEXT PRIMARY KEY,
          target_url      TEXT NOT NULL,
          utm_source      TEXT,
          utm_medium      TEXT,
          utm_campaign    TEXT,
          utm_content     TEXT,
          client_id       TEXT,
          created_at      TEXT NOT NULL,
          hit_count       INTEGER DEFAULT 0,
          first_hit_at    TEXT,
          last_hit_at     TEXT,
          last_referrer   TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_client ON short_links(client_id);
        """)


def create(target: str, utm_source: Optional[str] = None,
           utm_medium: Optional[str] = None, utm_campaign: Optional[str] = None,
           utm_content: Optional[str] = None, client_id: Optional[str] = None,
           mock: bool = False) -> Tuple[str, str]:
    """创建短链并写入本地账本，返回 ``(short_id, public_url)``。"""
    payload = {
        "target": target,
        "utm_source": utm_source,
        "utm_medium": utm_medium,
        "utm_campaign": utm_campaign,
        "utm_content": utm_content,
        "client_id": client_id,
    }
    base_url = os.getenv("CF_WORKERS_BASE", "https://r-tongwei.workers.dev").rstrip("/")
    if mock:
        material = "|".join(str(payload[key] or "") for key in payload)
        short_id = hashlib.sha256(material.encode("utf-8")).hexdigest()[:12]
        public_url = f"{base_url}/{short_id}"
    else:
        token = os.getenv("CF_WORKERS_TOKEN", "").strip()
        if not token or token == "PLACEHOLDER_TOKEN":
            raise RuntimeError("CF_WORKERS_TOKEN 未配置")
        response = requests.post(
            f"{base_url}/api/create",
            json=payload,
            headers={"X-Tongwei-Token": token},
            timeout=15,
        )
        response.raise_for_status()
        result = response.json()
        short_id, public_url = result["short_id"], result["public_url"]

    init_db()
    with _connect() as conn:
        conn.execute(
            """INSERT OR REPLACE INTO short_links
            (short_id, target_url, utm_source, utm_medium, utm_campaign,
             utm_content, client_id, created_at, hit_count)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)""",
            (short_id, target, utm_source, utm_medium, utm_campaign,
             utm_content, client_id, datetime.now(timezone.utc).isoformat()),
        )
    return short_id, public_url


def record_hit(short_id: str, referrer: Optional[str] = None) -> None:
    """更新本地账本的一次命中，供同步任务和冒烟测试使用。"""
    now = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        cursor = conn.execute(
            """UPDATE short_links SET hit_count = hit_count + 1,
            first_hit_at = COALESCE(first_hit_at, ?), last_hit_at = ?,
            last_referrer = ? WHERE short_id = ?""",
            (now, now, referrer, short_id),
        )
        if cursor.rowcount != 1:
            raise KeyError(f"短链不存在: {short_id}")


def _smoke() -> None:
    short_id, _ = create(
        "https://www.cnblogs.com/svccs/p/example.html",
        utm_source="cnblogs", utm_medium="article",
        utm_campaign="smoke", client_id="youguanche", mock=True,
    )
    record_hit(short_id, "https://www.cnblogs.com/")
    with _connect() as conn:
        row = conn.execute("SELECT * FROM short_links WHERE short_id = ?", (short_id,)).fetchone()
    if row is None or row["hit_count"] != 1:
        raise AssertionError("短链接 SQLite 冒烟测试失败")
    print(dict(row))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", action="store_true", help="执行纯本地冒烟测试")
    args = parser.parse_args()
    if args.smoke:
        _smoke()
    else:
        parser.print_help()
