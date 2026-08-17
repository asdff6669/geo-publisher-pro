import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

env_path = BASE_DIR / ".env"
if env_path.exists():
    load_dotenv(env_path, override=True)

# ---- DeepSeek（备用）----
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_API_URL = "https://api.deepseek.com/v1/chat/completions"
DEEPSEEK_MODEL = "deepseek-chat"

# ---- 通义千问（DashScope）----
DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY", "")
DASHSCOPE_API_URL = "https://dashscope.aliyuncs.com/api/v1/services/aigc/text-generation/generation"
DASHSCOPE_MODEL = "qwen-turbo"

# ---- 讯飞星火 ----
XUNFEI_API_KEY = os.getenv("XUNFEI_API_KEY", "")
XUNFEI_API_SECRET = os.getenv("XUNFEI_API_SECRET", "")
XUNFEI_API_URL = "https://spark-api-open.xf-yun.com/v1/chat/completions"
XUNFEI_MODEL = "generalv3"

# ---- 百度ERNIE ----
BAIDU_API_KEY = os.getenv("BAIDU_API_KEY", "")
BAIDU_SECRET_KEY = os.getenv("BAIDU_SECRET_KEY", "")
BAIDU_API_URL = "https://aip.baidubce.com/rpc/2.0/ai_custom/v1/wenxinworkshop/chat/completions"
BAIDU_MODEL = "ernie-bot-4"

# ---- TokenHub（主用，¥49 套餐）----
TOKENHUB_API_KEY = os.getenv("TOKENHUB_API_KEY", "")
TOKENHUB_BASE_URL = os.getenv("TOKENHUB_BASE_URL", "https://tokenhub.tencentcloudmaas.com/plan/v3")
TOKENHUB_MODEL = os.getenv("TOKENHUB_MODEL", "glm-5.2")

# ---- 当前启用的 LLM ----
# tokenhub = 用 ¥49 套餐（GLM-5.2），deepseek = 用 DeepSeek 按量
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "tokenhub").lower()

def get_llm_config() -> dict:
    """返回当前 LLM 的 api_key / api_url / model。"""
    if LLM_PROVIDER == "tokenhub":
        return {
            "api_key": TOKENHUB_API_KEY,
            "api_url": TOKENHUB_BASE_URL.rstrip("/") + "/chat/completions",
            "model": TOKENHUB_MODEL,
            "provider": "tokenhub",
        }
    return {
        "api_key": DEEPSEEK_API_KEY,
        "api_url": DEEPSEEK_API_URL,
        "model": DEEPSEEK_MODEL,
        "provider": "deepseek",
    }

DATA_DIR = BASE_DIR / "data"
KNOWLEDGE_DIR = DATA_DIR / "knowledge"
CONTENTS_DIR = DATA_DIR / "contents"
RECORDS_DIR = DATA_DIR / "records"
COOKIES_DIR = DATA_DIR / "cookies"
BACKUP_DIR = DATA_DIR / "backups"
DRAFTS_DIR = DATA_DIR / "drafts"
REJECTED_DIR = DRAFTS_DIR / "rejected"
TEMPLATES_DIR = BASE_DIR / "config" / "templates"
REGISTRY_PATH = BASE_DIR / "config" / "industries_registry.json"

for d in [DATA_DIR, KNOWLEDGE_DIR, CONTENTS_DIR, RECORDS_DIR, COOKIES_DIR, BACKUP_DIR,
          DRAFTS_DIR, REJECTED_DIR, TEMPLATES_DIR]:
    d.mkdir(parents=True, exist_ok=True)

MIN_QUALITY_SCORE = 0.75
MAX_GENERATION_ATTEMPTS = 5

# IndexNow（发完 cnblogs 后立即提交，24h 内进 Bing 索引）
INDEXNOW_HOST = os.getenv("INDEXNOW_HOST", "r-tongwei.workers.dev")
INDEXNOW_KEY = os.getenv("INDEXNOW_KEY", "PLACEHOLDER_KEY_REPLACE_LATER")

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


def save_env_key(api_key: str, provider: str = "deepseek"):
    """保存 API Key 到 .env。provider 决定写入哪个变量。"""
    lines = []
    if env_path.exists():
        with open(env_path, "r", encoding="utf-8") as f:
            lines = f.read().strip().splitlines()

    key_var = "TOKENHUB_API_KEY" if provider == "tokenhub" else "DEEPSEEK_API_KEY"
    found = False
    new_lines = []
    for line in lines:
        if line.startswith(f"{key_var}="):
            new_lines.append(f"{key_var}={api_key}")
            found = True
        else:
            new_lines.append(line)
    if not found:
        new_lines.append(f"{key_var}={api_key}")
    with open(env_path, "w", encoding="utf-8") as f:
        f.write("\n".join(new_lines) + "\n")
