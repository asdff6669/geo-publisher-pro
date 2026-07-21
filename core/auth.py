import os
import sqlite3
import json
import time
import secrets
import string
from datetime import datetime
from pathlib import Path
from passlib.hash import pbkdf2_sha256
from config.settings import DATA_DIR, BASE_DIR

DB_PATH = DATA_DIR / "users.db"
ENV_PATH = BASE_DIR / ".env"

MAX_LOGIN_FAILURES = 5      # 连续失败次数上限
LOCK_DURATION = 600         # 锁定时长（秒）
_login_failures = {}        # username -> {"count": int, "lock_until": float}


def get_db():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def _generate_strong_password(length=12):
    """生成随机强密码（至少含大小写字母和数字）"""
    alphabet = string.ascii_letters + string.digits
    while True:
        pwd = "".join(secrets.choice(alphabet) for _ in range(length))
        if (any(c.islower() for c in pwd)
                and any(c.isupper() for c in pwd)
                and any(c.isdigit() for c in pwd)):
            return pwd


def _resolve_admin_password():
    """
    解析 admin 初始密码：
    1. 优先读环境变量 ADMIN_INITIAL_PASSWORD
    2. 其次读 .env 中已有的 ADMIN_INITIAL_PASSWORD（不覆盖）
    3. 都没有则生成 12 位随机强密码，打印日志并追加写入 .env
    """
    pwd = os.getenv("ADMIN_INITIAL_PASSWORD", "").strip()
    if pwd:
        return pwd

    lines = []
    if ENV_PATH.exists():
        with open(ENV_PATH, "r", encoding="utf-8") as f:
            lines = f.read().splitlines()
    for line in lines:
        s = line.strip()
        if s.startswith("ADMIN_INITIAL_PASSWORD="):
            existing = s.split("=", 1)[1].strip()
            if existing:
                return existing

    pwd = _generate_strong_password(12)
    # 读-改-写：保留全部现有内容，仅追加一行
    with open(ENV_PATH, "w", encoding="utf-8") as f:
        content = "\n".join(lines)
        if content:
            content += "\n"
        content += f"ADMIN_INITIAL_PASSWORD={pwd}\n"
        f.write(content)
    print(f"[auth] 首次初始化：admin 初始密码为 {pwd} "
          f"（已写入 .env 的 ADMIN_INITIAL_PASSWORD，请登录后立即修改）", flush=True)
    return pwd


def get_lock_remaining(username):
    """返回该用户名登录锁定剩余秒数，未锁定返回 0"""
    rec = _login_failures.get(username)
    if not rec:
        return 0
    return max(0, int(rec.get("lock_until", 0) - time.time()))


def _record_failure(username):
    rec = _login_failures.setdefault(username, {"count": 0, "lock_until": 0})
    rec["count"] += 1
    if rec["count"] >= MAX_LOGIN_FAILURES:
        rec["lock_until"] = time.time() + LOCK_DURATION
        rec["count"] = 0


def init_db():
    conn = get_db()
    conn.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        display_name TEXT DEFAULT '',
        role TEXT DEFAULT 'user',
        created_at TEXT DEFAULT '',
        last_login TEXT DEFAULT ''
    )''')
    count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if count == 0:
        admin_pwd = _resolve_admin_password()
        conn.execute(
            "INSERT INTO users (username, password_hash, display_name, role, created_at) VALUES (?, ?, ?, ?, ?)",
            ("admin", pbkdf2_sha256.hash(admin_pwd), "管理员", "admin", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        )
    conn.commit()
    conn.close()


def create_user(username, password, display_name, role):
    if not username or not password:
        return False, "用户名和密码不能为空"
    if len(username) < 3:
        return False, "用户名至少3个字符"
    if len(password) < 6:
        return False, "密码至少6个字符"
    conn = get_db()
    existing = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    if existing:
        conn.close()
        return False, "用户名已存在"
    password_hash = pbkdf2_sha256.hash(password)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        "INSERT INTO users (username, password_hash, display_name, role, created_at) VALUES (?, ?, ?, ?, ?)",
        (username, password_hash, display_name or username, role or "user", now)
    )
    conn.commit()
    conn.close()
    return True, "注册成功"


def verify_user(username, password):
    remaining = get_lock_remaining(username)
    if remaining > 0:
        return None, f"登录失败次数过多，账户已锁定，请 {remaining // 60 + 1} 分钟后重试"
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    conn.close()
    if not user:
        _record_failure(username)
        return None, "用户名不存在"
    if not pbkdf2_sha256.verify(password, user["password_hash"]):
        _record_failure(username)
        return None, "密码错误"
    _login_failures.pop(username, None)
    conn = get_db()
    conn.execute("UPDATE users SET last_login = ? WHERE id = ?", (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), user["id"]))
    conn.commit()
    conn.close()
    return dict(user), "登录成功"


def list_users():
    conn = get_db()
    rows = conn.execute("SELECT id, username, display_name, role, created_at, last_login FROM users ORDER BY id").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def delete_user(user_id):
    conn = get_db()
    conn.execute("DELETE FROM users WHERE id = ? AND role != 'admin'", (user_id,))
    conn.commit()
    conn.close()


init_db()
