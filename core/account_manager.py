"""多账号矩阵数据层：客户/类目 -> 多平台账号台账。

数据文件默认 data/accounts.json，结构：
{
  "clients": [
    {"id", "name", "phone", "note", "industry_ids": [],
     "accounts": {"baijiahao": {"username": ..., "status": ...}}}
  ],
  "platforms_order": ["baijiahao", "sohu", "cnblogs", "csdn", "zhihu", "toutiao"]
}

向后兼容原则：client_id 为 None / '' / 'default' 时，cookies 路径、
API 凭据等行为与改造前的单账号模式完全一致。
"""
import json
import logging
import os
import shutil
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

try:
    from config.settings import BASE_DIR, DATA_DIR, COOKIES_DIR
except ImportError:  # 允许独立导入（如脚本直接运行）
    BASE_DIR = Path(__file__).resolve().parent.parent
    DATA_DIR = BASE_DIR / "data"
    COOKIES_DIR = DATA_DIR / "cookies"

logger = logging.getLogger(__name__)

# 按文件绝对路径分锁，多个 AccountManager 实例（按请求新建）也能互斥。
# 必须用 RLock：写方法持锁后会调用 _save/_load，内部还会再次进入同一锁。
_file_locks: Dict[str, threading.RLock] = {}
_file_locks_guard = threading.Lock()


def _get_file_lock(path: str) -> threading.RLock:
    with _file_locks_guard:
        if path not in _file_locks:
            _file_locks[path] = threading.RLock()
        return _file_locks[path]


# 平台展示顺序（与 accounts.json 的 platforms_order 保持一致）
PLATFORMS_ORDER = ["baijiahao", "sohu", "cnblogs", "csdn", "zhihu", "toutiao"]

# API 凭据类平台（非 cookies 登录）
API_PLATFORMS = {"cnblogs"}

# 视为“默认单账号”的 client_id 取值
DEFAULT_CLIENT_IDS = (None, "", "default")

# cookies 临期阈值：7 天
EXPIRING_THRESHOLD_SECONDS = 7 * 24 * 3600

# 各平台决定登录态的关键 Cookie 名。命中时只按这些 Cookie 判断有效/过期，
# 避免被无关短生命周期 Cookie（如 BAIDUID）误报 expired。
KEY_COOKIES = {
    "baijiahao": ["BDUSS", "BDUSS_BFESS", "STOKEN"],
    "csdn": ["UserToken", "UserName"],
    "zhihu": ["z_c0"],
    "toutiao": ["sessionid", "sessionid_ss"],
    "sohu": ["ppinf", "pprdig", "passport", "SUV"],
}

SEED_DATA = {
    "clients": [
        {
            "id": "youguanche",
            "name": "油罐车",
            "phone": "",
            "note": "默认类目（原单账号数据）",
            "industry_ids": [],
            "legacy_cookies": True,
            "accounts": {
                "baijiahao": {"username": "赵探长观察室", "status": "active"}
            },
        }
    ],
    "platforms_order": list(PLATFORMS_ORDER),
}


def _is_default_client(client_id) -> bool:
    return client_id in DEFAULT_CLIENT_IDS


class AccountManager:
    """客户-平台账号台账，线程安全，原子写入，JSON 损坏自动备份重建。"""

    def __init__(self, path=None):
        self.path = Path(path) if path else (DATA_DIR / "accounts.json")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = _get_file_lock(str(self.path.resolve()))
        if not self.path.exists():
            # 首次初始化写入种子数据；已存在则不覆盖
            self._save(SEED_DATA)

    # ---------- 内部：读写 ----------

    def _load(self) -> Dict:
        """读取台账；JSON 损坏时备份原文件并重建种子数据。"""
        if not self.path.exists() or self.path.stat().st_size == 0:
            return json.loads(json.dumps(SEED_DATA, ensure_ascii=False))
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, IOError) as e:
            logger.error("accounts.json 损坏，备份后重建: %s", e)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            corrupted = self.path.with_suffix(self.path.suffix + f".corrupted.{ts}")
            try:
                shutil.copy2(str(self.path), str(corrupted))
            except IOError:
                pass
            data = json.loads(json.dumps(SEED_DATA, ensure_ascii=False))
            self._save(data)
            return data
        if not isinstance(data, dict) or "clients" not in data:
            data = {"clients": [], "platforms_order": list(PLATFORMS_ORDER)}
        data.setdefault("clients", [])
        data.setdefault("platforms_order", list(PLATFORMS_ORDER))
        return data

    def _save(self, data: Dict):
        """原子写入：tmp -> 旧文件转 .bak -> replace（参考 knowledge_base.py）。"""
        tmp_path = self.path.with_suffix(self.path.suffix + ".tmp")
        with self._lock:
            try:
                with open(tmp_path, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                if self.path.exists():
                    os.replace(str(self.path), str(self.path) + ".bak")
                os.replace(str(tmp_path), str(self.path))
            except IOError as e:
                if tmp_path.exists():
                    tmp_path.unlink()
                logger.error("保存 accounts.json 失败: %s", e)
                raise RuntimeError(f"Failed to save {self.path}: {e}")

    @staticmethod
    def _find_client(data: Dict, client_id: str) -> Optional[Dict]:
        for c in data.get("clients", []):
            if c.get("id") == client_id:
                return c
        return None

    # ---------- 客户档案 ----------

    def list_clients(self) -> List[Dict]:
        with self._lock:
            return self._load().get("clients", [])

    def get_client(self, client_id: str) -> Optional[Dict]:
        with self._lock:
            return self._find_client(self._load(), client_id)

    def upsert_client(self, client: Dict) -> Dict:
        """新建或更新客户档案；更新时保留已有 accounts（除非显式传入）。"""
        client_id = client.get("id")
        if not client_id:
            raise ValueError("client 必须包含 id")
        with self._lock:
            data = self._load()
            existing = self._find_client(data, client_id)
            now = datetime.now().isoformat()
            if existing:
                accounts = client.get("accounts", existing.get("accounts", {}))
                merged = {
                    **existing,
                    **{k: v for k, v in client.items() if k != "accounts"},
                    "accounts": accounts,
                    "updated_at": now,
                }
                idx = data["clients"].index(existing)
                data["clients"][idx] = merged
                self._save(data)
                return merged
            record = {
                "id": client_id,
                "name": client.get("name", client_id),
                "phone": client.get("phone", ""),
                "note": client.get("note", ""),
                "industry_ids": client.get("industry_ids", []),
                "accounts": client.get("accounts", {}),
                "created_at": now,
                "updated_at": now,
            }
            data["clients"].append(record)
            self._save(data)
            return record

    def delete_client(self, client_id: str) -> bool:
        with self._lock:
            data = self._load()
            before = len(data.get("clients", []))
            data["clients"] = [c for c in data["clients"] if c.get("id") != client_id]
            if len(data["clients"]) < before:
                self._save(data)
                return True
            return False

    # ---------- 平台账号 ----------

    def set_account(self, client_id: str, platform: str, info: Dict) -> Dict:
        """登记/更新某客户某平台账号信息（合并写入，不覆盖未提供字段）。

        info 可含 username/phone/token/cookies_file/status/note/expires_at，
        以及 cnblogs 的 blogname。客户不存在时自动创建最小档案。
        """
        with self._lock:
            data = self._load()
            client = self._find_client(data, client_id)
            if client is None:
                client = {
                    "id": client_id,
                    "name": client_id,
                    "phone": "",
                    "note": "由 set_account 自动创建",
                    "industry_ids": [],
                    "accounts": {},
                    "created_at": datetime.now().isoformat(),
                }
                data["clients"].append(client)
            client.setdefault("accounts", {})
            old = client["accounts"].get(platform, {})
            account = {**old, **info, "updated_at": datetime.now().isoformat()}
            client["accounts"][platform] = account
            client["updated_at"] = datetime.now().isoformat()
            self._save(data)
            return account

    def remove_account(self, client_id: str, platform: str) -> bool:
        with self._lock:
            data = self._load()
            client = self._find_client(data, client_id)
            if not client or platform not in client.get("accounts", {}):
                return False
            del client["accounts"][platform]
            client["updated_at"] = datetime.now().isoformat()
            self._save(data)
            return True

    # ---------- 路径与凭据（向后兼容关键） ----------

    def get_cookies_path(self, client_id, platform: str) -> Path:
        """cookies 文件路径。

        - client_id 为 None/''/'default'：返回旧格式 data/cookies/{platform}.json；
        - 否则优先新格式 {client_id}_{platform}.json；
        - 仅当客户在 accounts.json 中标记 "legacy_cookies": true（原单账号数据
          归属该客户）且新格式不存在时，才回退旧格式；普通新客户绝不回退，
          避免误用其他客户的登录态。
        """
        legacy = COOKIES_DIR / f"{platform}.json"
        if _is_default_client(client_id):
            return legacy
        new_path = COOKIES_DIR / f"{client_id}_{platform}.json"
        if new_path.exists():
            return new_path
        client = self.get_client(client_id)
        if client and client.get("legacy_cookies") and legacy.exists():
            return legacy
        return new_path

    def get_api_credentials(self, client_id, platform: str) -> Optional[Dict]:
        """API 类平台凭据（如 cnblogs -> {'blogname', 'token'}）。

        - 普通客户：仅取该客户 accounts[platform] 中的配置，未配置返回 None；
        - default/None：cnblogs 回退环境变量 CNBLOGS_BLOGNAME / CNBLOGS_TOKEN；
        - 非 API 平台返回 None。
        """
        if platform not in API_PLATFORMS:
            return None
        if _is_default_client(client_id):
            if platform == "cnblogs":
                blogname = os.getenv("CNBLOGS_BLOGNAME", "").strip()
                token = os.getenv("CNBLOGS_TOKEN", "").strip()
                if blogname and token:
                    return {"blogname": blogname, "token": token}
            return None
        client = self.get_client(client_id)
        if not client:
            return None
        info = client.get("accounts", {}).get(platform)
        if not info:
            return None
        if platform == "cnblogs":
            blogname = str(info.get("blogname", "")).strip()
            token = str(info.get("token", "")).strip()
            if blogname and token:
                return {"blogname": blogname, "token": token}
            return None
        token = str(info.get("token", "")).strip()
        return {"token": token} if token else None

    # ---------- 状态检查 ----------

    def check_status(self, client_id, platform: str) -> Dict:
        """返回 {'status', 'expires_at', 'detail'}。

        - cookies 类平台：扫描 cookie 文件 expires 最小值
          （无文件=not_configured，已过=expired，<7 天=expiring，否则 active）；
        - API 类平台（cnblogs）：有凭据即 active。
        """
        if platform in API_PLATFORMS:
            creds = self.get_api_credentials(client_id, platform)
            if creds:
                return {
                    "status": "active",
                    "expires_at": None,
                    "detail": "API 凭据已配置（MetaWeblog 令牌长期有效，失效需重新获取）",
                }
            return {
                "status": "not_configured",
                "expires_at": None,
                "detail": "未配置 API 凭据（需要 blogname 与 token）",
            }

        cookies_path = self.get_cookies_path(client_id, platform)
        if not cookies_path.exists():
            return {
                "status": "not_configured",
                "expires_at": None,
                "detail": f"cookies 文件不存在：{cookies_path.name}",
            }
        try:
            with open(cookies_path, "r", encoding="utf-8") as f:
                cookies = json.load(f)
        except (json.JSONDecodeError, IOError):
            return {
                "status": "not_configured",
                "expires_at": None,
                "detail": f"cookies 文件损坏或不可读：{cookies_path.name}",
            }
        if not isinstance(cookies, list):
            cookies = []
        now = time.time()
        # 命中关键登录 Cookie 名时，只按这些 Cookie 判断（同名多条取最大 expires，
        # expires<=0 视为会话态长期有效）；未命中再回退到通用启发式。
        key_names = KEY_COOKIES.get(platform, [])
        if key_names:
            key_best: Dict[str, float] = {}
            for c in cookies:
                if not isinstance(c, dict):
                    continue
                name = c.get("name")
                if name not in key_names:
                    continue
                exp = c.get("expires")
                if not isinstance(exp, (int, float)):
                    exp = -1
                if name not in key_best or exp > key_best[name]:
                    key_best[name] = exp
            if key_best:
                valid_exps = [e for e in key_best.values() if e <= 0 or e > now]
                if not valid_exps:
                    worst = max(key_best.values())
                    return {
                        "status": "expired",
                        "expires_at": worst,
                        "detail": f"关键登录 Cookie（{', '.join(sorted(key_best))}）已全部过期，需重新登录",
                    }
                positive = [e for e in valid_exps if e > 0]
                if not positive:
                    return {
                        "status": "active",
                        "expires_at": None,
                        "detail": f"关键登录 Cookie（{', '.join(sorted(key_best))}）为会话态，按有效处理",
                    }
                ref = max(positive)
                remaining = ref - now
                if remaining < EXPIRING_THRESHOLD_SECONDS:
                    days = remaining / 86400
                    return {
                        "status": "expiring",
                        "expires_at": ref,
                        "detail": f"关键登录 Cookie 将在 {days:.1f} 天后（{datetime.fromtimestamp(ref).strftime('%Y-%m-%d %H:%M')}）过期，建议提前重新登录",
                    }
                return {
                    "status": "active",
                    "expires_at": ref,
                    "detail": f"关键登录 Cookie 有效至 {datetime.fromtimestamp(ref).strftime('%Y-%m-%d %H:%M')}",
                }
        # expires>0 为有效过期时间戳；-1/0 为会话 Cookie，不参与过期判断
        expires_list = [
            c.get("expires")
            for c in cookies
            if isinstance(c, dict)
            and isinstance(c.get("expires"), (int, float))
            and c.get("expires") > 0
        ]
        if not expires_list:
            return {
                "status": "active",
                "expires_at": None,
                "detail": "仅含会话 Cookie（无过期时间），按有效处理",
            }
        min_expires = min(expires_list)
        if min_expires <= now:
            return {
                "status": "expired",
                "expires_at": min_expires,
                "detail": f"最早过期的 Cookie 已于 {datetime.fromtimestamp(min_expires).strftime('%Y-%m-%d %H:%M')} 过期，需重新登录",
            }
        remaining = min_expires - now
        if remaining < EXPIRING_THRESHOLD_SECONDS:
            days = remaining / 86400
            return {
                "status": "expiring",
                "expires_at": min_expires,
                "detail": f"最早过期的 Cookie 将在 {days:.1f} 天后（{datetime.fromtimestamp(min_expires).strftime('%Y-%m-%d %H:%M')}）过期，建议提前重新登录",
            }
        return {
            "status": "active",
            "expires_at": min_expires,
            "detail": f"cookies 有效，最早 {datetime.fromtimestamp(min_expires).strftime('%Y-%m-%d %H:%M')} 过期",
        }

    # ---------- 矩阵视图 ----------

    def matrix(self) -> List[Dict]:
        """每个客户一行：{id, name, phone, accounts: {platform: {...}}}。

        accounts 覆盖 platforms_order 中全部平台，每项为
        set_account 登记信息 + check_status 实时状态（status/expires_at/detail 以实时检测为准）。
        """
        with self._lock:
            data = self._load()
            order = data.get("platforms_order") or PLATFORMS_ORDER
            clients = [json.loads(json.dumps(c, ensure_ascii=False)) for c in data.get("clients", [])]
        rows = []
        for client in clients:
            accounts = {}
            for platform in order:
                info = client.get("accounts", {}).get(platform, {})
                status = self.check_status(client.get("id"), platform)
                accounts[platform] = {**info, **status}
            rows.append(
                {
                    "id": client.get("id"),
                    "name": client.get("name"),
                    "phone": client.get("phone", ""),
                    "accounts": accounts,
                }
            )
        return rows
