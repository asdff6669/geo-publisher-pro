import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

env_path = BASE_DIR / ".env"
if env_path.exists():
    load_dotenv(env_path, override=True)

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_API_URL = "https://api.deepseek.com/v1/chat/completions"

DATA_DIR = BASE_DIR / "data"
KNOWLEDGE_DIR = DATA_DIR / "knowledge"
CONTENTS_DIR = DATA_DIR / "contents"
RECORDS_DIR = DATA_DIR / "records"
COOKIES_DIR = DATA_DIR / "cookies"
BACKUP_DIR = DATA_DIR / "backups"
TEMPLATES_DIR = BASE_DIR / "config" / "templates"
REGISTRY_PATH = BASE_DIR / "config" / "industries_registry.json"

for d in [DATA_DIR, KNOWLEDGE_DIR, CONTENTS_DIR, RECORDS_DIR, COOKIES_DIR, BACKUP_DIR, TEMPLATES_DIR]:
    d.mkdir(parents=True, exist_ok=True)

MIN_QUALITY_SCORE = 0.85
MAX_GENERATION_ATTEMPTS = 3

PLATFORMS = {
    "baijiahao": {"name": "百家号", "weight": 1.0, "max_title": 30},
    "zhihu": {"name": "知乎", "weight": 0.9, "max_title": 50},
    "sohu": {"name": "搜狐", "weight": 0.8, "max_title": 40},
    "cnblogs": {"name": "博客园", "weight": 0.7, "max_title": 100},
    "csdn": {"name": "CSDN", "weight": 0.75, "max_title": 100},
    "toutiao": {"name": "头条号", "weight": 0.85, "max_title": 30},
    "weixin": {"name": "微信公众号", "weight": 0.9, "max_title": 64},
    "douyin": {"name": "抖音图文", "weight": 0.75, "max_title": 55},
    "bilibili": {"name": "B站", "weight": 0.7, "max_title": 40}
}


def save_env_key(api_key: str):
    lines = []
    if env_path.exists():
        with open(env_path, "r", encoding="utf-8") as f:
            lines = f.read().strip().splitlines()
    found = False
    new_lines = []
    for line in lines:
        if line.startswith("DEEPSEEK_API_KEY="):
            new_lines.append(f"DEEPSEEK_API_KEY={api_key}")
            found = True
        else:
            new_lines.append(line)
    if not found:
        new_lines.append(f"DEEPSEEK_API_KEY={api_key}")
    with open(env_path, "w", encoding="utf-8") as f:
        f.write("\n".join(new_lines) + "\n")
