import os
import re
import json
import logging
import sqlite3
import requests
from pathlib import Path
from typing import List, Dict, Optional, Any
from datetime import datetime

logger = logging.getLogger(__name__)

# ---- 路径配置 ----
BASE_DIR = Path(r"E:\Geo发布系统\geo-publisher-pro")
ENV_PATH = BASE_DIR / ".env"
DB_PATH = BASE_DIR / "data" / "monitor.db"

# ---- DeepSeek API 配置 ----
DEEPSEEK_API_URL = "https://api.deepseek.com/v1/chat/completions"
DEEPSEEK_MODEL = "deepseek-chat"

# ---- 加载 .env ----
def _load_env() -> Dict[str, str]:
    """从 .env 文件加载环境变量"""
    env_vars = {}
    if ENV_PATH.exists():
        with open(ENV_PATH, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, _, value = line.partition("=")
                    env_vars[key.strip()] = value.strip()
    return env_vars

_env_vars = _load_env()
DEEPSEEK_API_KEY = _env_vars.get("DEEPSEEK_API_KEY", os.getenv("DEEPSEEK_API_KEY", ""))

# ---- 数据库操作 ----
def _get_db() -> sqlite3.Connection:
    """获取数据库连接，确保 keyword_library 表存在且结构正确"""
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")

    # 检查表是否存在
    cursor = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='keyword_library'"
    )
    table_exists = cursor.fetchone() is not None

    if not table_exists:
        # 创建新表
        conn.executescript("""
            CREATE TABLE keyword_library (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id TEXT NOT NULL,
                keyword TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'general',
                search_volume INTEGER DEFAULT 0,
                difficulty INTEGER DEFAULT 0,
                keyword_type TEXT DEFAULT '',
                source TEXT DEFAULT 'manual',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
        """)

    # 检查并添加缺失的列（兼容已有表结构迁移）
    cursor = conn.execute("PRAGMA table_info(keyword_library)")
    existing_cols = {row[1] for row in cursor.fetchall()}

    needed_cols = [
        ("category", "TEXT NOT NULL DEFAULT 'general'"),
        ("search_volume", "INTEGER DEFAULT 0"),
        ("difficulty", "INTEGER DEFAULT 0"),
        ("keyword_type", "TEXT DEFAULT ''"),
        ("source", "TEXT DEFAULT 'manual'"),
        ("updated_at", "TEXT"),
    ]

    for col_name, col_def in needed_cols:
        if col_name not in existing_cols:
            conn.execute(f"ALTER TABLE keyword_library ADD COLUMN {col_name} {col_def}")

    # 确保索引存在
    conn.execute("CREATE INDEX IF NOT EXISTS idx_kwlib_client ON keyword_library(client_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_kwlib_category ON keyword_library(category)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_kwlib_keyword ON keyword_library(keyword)")

    conn.commit()
    return conn


# ---- DeepSeek API 调用 ----
def _call_deepseek(prompt: str, temperature: float = 0.7, max_tokens: int = 4000) -> str:
    """调用 DeepSeek API 并返回文本内容"""
    if not DEEPSEEK_API_KEY:
        raise RuntimeError("DeepSeek API key not configured. Please set DEEPSEEK_API_KEY in .env")

    resp = requests.post(
        DEEPSEEK_API_URL,
        headers={
            "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": DEEPSEEK_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            "max_tokens": max_tokens,
        },
        timeout=120,
    )
    resp.raise_for_status()
    data = resp.json()
    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
    return content


def _parse_json_from_llm(text: str) -> Any:
    """从 LLM 返回的文本中解析 JSON"""
    text = text.strip()
    # 尝试直接解析
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # 尝试从 markdown code block 中提取
    match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1).strip())
        except json.JSONDecodeError:
            pass
    # 尝试找到 JSON 数组或对象
    match = re.search(r"\[[\s\S]*\]", text)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass
    match = re.search(r"\{[\s\S]*\}", text)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass
    logger.warning("Failed to parse JSON from LLM response: %s", text[:200])
    return None


# ---- 核心功能 ----

def mine_keywords(client_id: str, industry: str, product_type: str, count: int = 50) -> List[Dict[str, Any]]:
    """
    使用 LLM 基于行业上下文挖掘关键词。

    Args:
        client_id: 客户端/项目标识
        industry: 行业名称
        product_type: 产品类型
        count: 需要生成的关键词数量

    Returns:
        关键词列表，每个元素包含 keyword, type, search_volume, difficulty
    """
    prompt = f"""你是一个专业的SEO关键词挖掘专家。请为以下业务生成 {count} 个高质量关键词：

行业：{industry}
产品类型：{product_type}

请生成以下四类关键词（尽量均匀分布）：
1. 长尾关键词（3-5个词组成的精准短语）
2. 疑问型关键词（以"怎么"、"如何"、"哪个"、"什么"、"为什么"等开头）
3. 对比型关键词（包含"vs"、"对比"、"区别"、"哪个好"等）
4. 购买意向关键词（包含"价格"、"多少钱"、"推荐"、"购买"、"报价"、"费用"等）

请以 JSON 数组格式返回，每个元素包含：
- keyword: 关键词文本
- type: 关键词类型（long_tail / question / comparison / buyer_intent）
- reason: 选择该关键词的简要理由（1句话）

只返回 JSON 数组，不要包含其他文字。"""

    content = _call_deepseek(prompt, temperature=0.8, max_tokens=4000)
    result = _parse_json_from_llm(content)

    if not isinstance(result, list):
        logger.error("LLM did not return a valid list for mine_keywords")
        return []

    keywords = []
    now = datetime.now().isoformat()
    for item in result:
        if isinstance(item, dict) and "keyword" in item:
            kw = item["keyword"].strip()
            if kw:
                keywords.append({
                    "client_id": client_id,
                    "keyword": kw,
                    "category": item.get("type", "general"),
                    "search_volume": estimate_search_volume(kw),
                    "difficulty": estimate_difficulty(kw),
                    "keyword_type": item.get("type", ""),
                    "source": "mined",
                    "reason": item.get("reason", ""),
                    "created_at": now,
                    "updated_at": now,
                })

    logger.info("Mined %d keywords for client %s, industry=%s", len(keywords), client_id, industry)
    return keywords


def estimate_search_volume(keyword: str) -> int:
    """
    基于关键词模式估算相对搜索量（1-100分）。

    评分规则：
    - 基础分：30
    - 长度适中（4-12字）：+20
    - 包含疑问词：+15
    - 包含商业意图词：+15
    - 包含地域词：+10
    - 过长（>20字）或过短（<2字）：-10

    Args:
        keyword: 关键词文本

    Returns:
        搜索量评分（1-100）
    """
    score = 30
    kw = keyword.strip()
    length = len(kw)

    # 长度评分
    if 4 <= length <= 12:
        score += 20
    elif 2 <= length < 4:
        score += 10
    elif 12 < length <= 20:
        score += 5
    elif length > 20 or length < 2:
        score -= 10

    # 疑问词加分
    question_words = ["怎么", "如何", "哪个", "什么", "为什么", "哪里", "怎样", "是否", "吗", "呢", "？", "?"]
    if any(w in kw for w in question_words):
        score += 15

    # 商业意图词加分
    commercial_words = ["价格", "多少钱", "推荐", "购买", "报价", "费用", "品牌", "排行", "排行榜", "哪个好", "对比", "区别", "vs", "选购", "入手"]
    if any(w in kw.lower() for w in commercial_words):
        score += 15

    # 地域词加分
    location_words = ["北京", "上海", "广州", "深圳", "中国", "国内", "本地", "附近", "加盟"]
    if any(w in kw for w in location_words):
        score += 10

    # 数字加分（如"2024"、"10大"等）
    if re.search(r"\d+", kw):
        score += 5

    return max(1, min(100, score))


def estimate_difficulty(keyword: str) -> int:
    """
    基于关键词类型和长度估算竞争难度（1-100分）。

    评分规则：
    - 基础分：30
    - 关键词越短，竞争越大（2字以内：+30，3-4字：+20，5-8字：+10，>8字：-5）
    - 包含商业意图词：+15
    - 包含品牌词：+10
    - 疑问型关键词：-10（竞争相对较小）
    - 长尾词（>6字且有修饰词）：-10

    Args:
        keyword: 关键词文本

    Returns:
        竞争难度评分（1-100，越高越难）
    """
    score = 30
    kw = keyword.strip().lower()
    length = len(keyword.strip())

    # 长度与竞争关系
    if length <= 2:
        score += 30
    elif length <= 4:
        score += 20
    elif length <= 8:
        score += 10
    else:
        score -= 5

    # 商业意图词（通常竞争激烈）
    commercial_words = ["价格", "多少钱", "购买", "报价", "费用", "品牌", "排行", "排行榜", "选购"]
    if any(w in kw for w in commercial_words):
        score += 15

    # 疑问型关键词（竞争相对较小）
    question_words = ["怎么", "如何", "为什么", "哪里", "怎样", "是否"]
    if any(w in kw for w in question_words):
        score -= 10

    # 包含对比词（中等竞争）
    compare_words = ["vs", "对比", "区别", "哪个好", "比较"]
    if any(w in kw for w in compare_words):
        score += 5

    # 长尾词特征（多个修饰词/空格）
    if length > 6 and (" " in kw or len(re.findall(r"[\u4e00-\u9fff]", keyword.strip())) > 6):
        score -= 10

    # 包含英文（竞争可能更大）
    if re.search(r"[a-zA-Z]", kw):
        score += 5

    return max(1, min(100, score))


def save_keywords(client_id: str, keywords: List[Dict[str, Any]], category: str = "general") -> int:
    """
    保存关键词列表到 keyword_library 表。

    Args:
        client_id: 客户端/项目标识
        keywords: 关键词列表，每个元素为 dict，至少包含 keyword 键
        category: 关键词分类

    Returns:
        成功保存的关键词数量
    """
    if not keywords:
        return 0

    conn = _get_db()
    now = datetime.now().isoformat()
    saved_count = 0

    try:
        for kw_item in keywords:
            if isinstance(kw_item, str):
                keyword_text = kw_item.strip()
                kw_category = category
                search_volume = estimate_search_volume(keyword_text)
                difficulty = estimate_difficulty(keyword_text)
                kw_type = ""
            elif isinstance(kw_item, dict):
                keyword_text = kw_item.get("keyword", "").strip()
                kw_category = kw_item.get("category", category)
                search_volume = kw_item.get("search_volume", estimate_search_volume(keyword_text))
                difficulty = kw_item.get("difficulty", estimate_difficulty(keyword_text))
                kw_type = kw_item.get("keyword_type", kw_item.get("type", ""))
            else:
                continue

            if not keyword_text:
                continue

            # 获取所有列以兼容不同表结构
            cursor = conn.execute("PRAGMA table_info(keyword_library)")
            all_cols = {row[1] for row in cursor.fetchall()}

            fields = ["client_id", "keyword", "category", "search_volume", "difficulty",
                      "keyword_type", "source", "created_at", "updated_at"]
            values = [client_id, keyword_text, kw_category, search_volume, difficulty,
                      kw_type,
                      kw_item.get("source", "manual") if isinstance(kw_item, dict) else "manual",
                      now, now]

            # 如果表有 first_seen_date 列，添加它
            if "first_seen_date" in all_cols:
                fields.append("first_seen_date")
                values.append(now)
            # 如果表有 is_active 列，添加它
            if "is_active" in all_cols:
                fields.append("is_active")
                values.append(1)

            placeholders = ", ".join(["?"] * len(fields))
            col_names = ", ".join(fields)
            conn.execute(
                f"INSERT INTO keyword_library ({col_names}) VALUES ({placeholders})",
                values
            )
            saved_count += 1

        conn.commit()
        logger.info("Saved %d keywords for client %s", saved_count, client_id)
    except Exception as e:
        conn.rollback()
        logger.error("Error saving keywords: %s", e)
        raise
    finally:
        conn.close()

    return saved_count


def get_keyword_suggestions(client_id: str, seed_keyword: str, count: int = 20) -> List[Dict[str, Any]]:
    """
    使用 LLM 扩展种子关键词为相关关键词。

    Args:
        client_id: 客户端/项目标识
        seed_keyword: 种子关键词
        count: 需要生成的相关关键词数量

    Returns:
        相关关键词列表
    """
    prompt = f"""你是一个SEO关键词扩展专家。请基于以下种子关键词，生成 {count} 个相关的搜索关键词：

种子关键词：{seed_keyword}

请生成以下类型的扩展关键词：
1. 同义词/近义词替换
2. 上下游相关词（应用场景、上游原材料、下游产品等）
3. 用户搜索意图变体（信息型、导航型、交易型）
4. 行业黑话/专业术语变体

请以 JSON 数组格式返回，每个元素包含：
- keyword: 关键词文本
- relation: 与种子词的关系（synonym / upstream / downstream / intent_variant / jargon）
- search_intent: 搜索意图（informational / navigational / transactional）

只返回 JSON 数组，不要包含其他文字。"""

    content = _call_deepseek(prompt, temperature=0.7, max_tokens=3000)
    result = _parse_json_from_llm(content)

    if not isinstance(result, list):
        logger.error("LLM did not return a valid list for get_keyword_suggestions")
        return []

    keywords = []
    now = datetime.now().isoformat()
    for item in result:
        if isinstance(item, dict) and "keyword" in item:
            kw = item["keyword"].strip()
            if kw:
                keywords.append({
                    "client_id": client_id,
                    "keyword": kw,
                    "category": item.get("relation", "related"),
                    "search_volume": estimate_search_volume(kw),
                    "difficulty": estimate_difficulty(kw),
                    "keyword_type": item.get("relation", ""),
                    "source": "suggestion",
                    "seed_keyword": seed_keyword,
                    "search_intent": item.get("search_intent", ""),
                    "created_at": now,
                    "updated_at": now,
                })

    logger.info("Generated %d suggestions for seed keyword '%s'", len(keywords), seed_keyword)
    return keywords


def get_library(client_id: str, category: Optional[str] = None, page: int = 1, per_page: int = 50) -> Dict[str, Any]:
    """
    从关键词库中返回分页的关键词列表。

    Args:
        client_id: 客户端/项目标识
        category: 分类筛选（None 表示所有分类）
        page: 页码（从1开始）
        per_page: 每页数量

    Returns:
        包含 items, total, page, per_page, total_pages 的字典
    """
    conn = _get_db()
    try:
        # 构建查询条件
        where_clause = "WHERE client_id = ?"
        params: list = [client_id]

        if category:
            where_clause += " AND category = ?"
            params.append(category)

        # 获取总数
        count_sql = f"SELECT COUNT(*) FROM keyword_library {where_clause}"
        total = conn.execute(count_sql, params).fetchone()[0]

        # 分页查询
        offset = (page - 1) * per_page
        query_sql = f"""
            SELECT id, client_id, keyword, category, search_volume, difficulty,
                   keyword_type, source, created_at, updated_at
            FROM keyword_library
            {where_clause}
            ORDER BY created_at DESC, id DESC
            LIMIT ? OFFSET ?
        """
        cursor = conn.execute(query_sql, params + [per_page, offset])
        rows = cursor.fetchall()

        items = []
        for row in rows:
            items.append({
                "id": row["id"],
                "client_id": row["client_id"],
                "keyword": row["keyword"],
                "category": row["category"],
                "search_volume": row["search_volume"],
                "difficulty": row["difficulty"],
                "keyword_type": row["keyword_type"],
                "source": row["source"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            })

        total_pages = (total + per_page - 1) // per_page if total > 0 else 1

        return {
            "items": items,
            "total": total,
            "page": page,
            "per_page": per_page,
            "total_pages": total_pages,
        }
    finally:
        conn.close()


def get_training_status(client_id: str) -> Dict[str, Any]:
    """
    返回关键词训练的统计状态。

    Args:
        client_id: 客户端/项目标识

    Returns:
        包含 total_keywords, categories, avg_difficulty, avg_volume,
        category_breakdown, source_breakdown 的字典
    """
    conn = _get_db()
    try:
        # 总关键词数
        row = conn.execute(
            "SELECT COUNT(*) FROM keyword_library WHERE client_id = ?",
            (client_id,)
        ).fetchone()
        total_keywords = row[0] if row else 0

        # 分类统计
        cursor = conn.execute(
            """SELECT category, COUNT(*) as cnt
               FROM keyword_library
               WHERE client_id = ?
               GROUP BY category
               ORDER BY cnt DESC""",
            (client_id,)
        )
        categories = {row["category"]: row["cnt"] for row in cursor.fetchall()}

        # 平均难度和搜索量
        row = conn.execute(
            """SELECT AVG(difficulty) as avg_diff, AVG(search_volume) as avg_vol
               FROM keyword_library
               WHERE client_id = ?""",
            (client_id,)
        ).fetchone()
        avg_difficulty = round(row["avg_diff"], 1) if row["avg_diff"] else 0
        avg_volume = round(row["avg_vol"], 1) if row["avg_vol"] else 0

        # 来源分布
        cursor = conn.execute(
            """SELECT source, COUNT(*) as cnt
               FROM keyword_library
               WHERE client_id = ?
               GROUP BY source""",
            (client_id,)
        )
        source_breakdown = {row["source"]: row["cnt"] for row in cursor.fetchall()}

        # 难度分布
        cursor = conn.execute(
            """SELECT
                 CASE
                   WHEN difficulty <= 20 THEN 'very_easy'
                   WHEN difficulty <= 40 THEN 'easy'
                   WHEN difficulty <= 60 THEN 'medium'
                   WHEN difficulty <= 80 THEN 'hard'
                   ELSE 'very_hard'
                 END as diff_level,
                 COUNT(*) as cnt
               FROM keyword_library
               WHERE client_id = ?
               GROUP BY diff_level""",
            (client_id,)
        )
        difficulty_breakdown = {row["diff_level"]: row["cnt"] for row in cursor.fetchall()}

        return {
            "client_id": client_id,
            "total_keywords": total_keywords,
            "categories": categories,
            "category_count": len(categories),
            "avg_difficulty": avg_difficulty,
            "avg_volume": avg_volume,
            "source_breakdown": source_breakdown,
            "difficulty_breakdown": difficulty_breakdown,
        }
    finally:
        conn.close()


# ---- 便捷函数 ----

def mine_and_save(client_id: str, industry: str, product_type: str, count: int = 50) -> Dict[str, Any]:
    """
    挖掘关键词并保存到数据库的便捷函数。

    Args:
        client_id: 客户端/项目标识
        industry: 行业名称
        product_type: 产品类型
        count: 需要生成的关键词数量

    Returns:
        包含 mined_count, saved_count 的字典
    """
    keywords = mine_keywords(client_id, industry, product_type, count)
    saved = save_keywords(client_id, keywords)
    return {
        "mined_count": len(keywords),
        "saved_count": saved,
        "keywords": keywords,
    }


def expand_and_save(client_id: str, seed_keyword: str, count: int = 20) -> Dict[str, Any]:
    """
    扩展种子关键词并保存到数据库的便捷函数。

    Args:
        client_id: 客户端/项目标识
        seed_keyword: 种子关键词
        count: 需要生成的相关关键词数量

    Returns:
       包含 generated_count, saved_count 的字典
    """
    keywords = get_keyword_suggestions(client_id, seed_keyword, count)
    saved = save_keywords(client_id, keywords)
    return {
        "generated_count": len(keywords),
        "saved_count": saved,
        "keywords": keywords,
    }
