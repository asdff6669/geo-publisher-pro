"""CSDN 发布器 - 走 CSDN 博客后台内部 API（比模拟编辑器稳定）

原理：CSDN 的 Markdown 编辑器（editor.csdn.net）保存文章时调用
    POST https://blog-console-api.csdn.net/v1/mdeditor/saveArticle
只要带上登录态 Cookie 即可直接发文，无需 Playwright 模拟编辑器。

Cookie 获取：运行项目根目录 login_csdn.py 手动登录一次，
Cookie 会保存到 data/cookies/csdn.json（Playwright 导出的 cookie 数组，
与百家号 cookie 文件格式相同）。
"""
import json
import time
from typing import Dict, List, Optional, Tuple
from urllib.parse import unquote

import httpx

from config.settings import COOKIES_DIR

try:
    from core.account_manager import AccountManager
except ImportError:  # account_manager 由并行工程师实现，未就绪时回退旧默认路径
    AccountManager = None

SAVE_ARTICLE_API = "https://blog-console-api.csdn.net/v1/mdeditor/saveArticle"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
REFERER = "https://editor.csdn.net/"


class CsdnPublisher:
    """CSDN 博客发布器（内部 API 方式）。

    publish() 返回 dict，约定与 BaijiahaoPublisher 一致：
        status:   published / draft / failed / login_required / not_configured
        message:  中文友好提示
        url:      文章链接（成功时）
        time:     %Y-%m-%d %H:%M:%S
    """

    def __init__(self, timeout: float = 30.0, client_id=None):
        # client_id 为 None 时 AccountManager 自动回退旧格式 data/cookies/csdn.json
        if AccountManager is not None:
            self.cookies_file = AccountManager().get_cookies_path(client_id, 'csdn')
        else:
            self.cookies_file = COOKIES_DIR / "csdn.json"
        self.client_id = client_id
        self.timeout = timeout

    # ------------------------------------------------------------------ #
    # 公开接口
    # ------------------------------------------------------------------ #
    def publish(
        self,
        title: str,
        content: str,
        tags: List[str],
        images: List[str] = None,
        auto_publish: bool = True,
    ) -> Dict:
        """发布文章到 CSDN。

        Args:
            title:        文章标题
            content:      Markdown 原文（CSDN 编辑器原生支持 Markdown，直接透传）
            tags:         标签列表，会转成逗号分隔字符串（CSDN 最多 5 个）
            images:       预留参数。本地图片无法通过该接口上传，正文中引用的
                          本地图片需先自行托管为可访问的 URL
            auto_publish: True 直接发布（status=0），False 存草稿（status=2）
        """
        result = {
            "platform": "csdn",
            "title": title,
            "status": "failed",
            "url": "",
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        }

        # 1. 读取 Cookie
        cookie_header, username, err = self._load_cookies()
        if err == "not_configured":
            result["status"] = "not_configured"
            result["message"] = (
                "未找到 CSDN Cookie 文件（data/cookies/csdn.json）。"
                "请先运行 login_csdn.py 完成登录后再发布。"
            )
            return result
        if err == "login_required" or not cookie_header:
            result["status"] = "login_required"
            result["message"] = (
                "CSDN Cookie 为空或已全部过期，请重新运行 login_csdn.py 登录。"
            )
            return result

        # 2. 组装请求
        payload = {
            "title": title,
            # CSDN 编辑器原生支持 Markdown，直接传项目原文
            "markdowncontent": content,
            "content": "",
            "tags": ",".join(tags[:5]) if tags else "",
            # 0=直接发布，2=存草稿
            "status": 0 if auto_publish else 2,
            "type": "original",
            "original_link": "",
            "authorized_status": False,
            "noted": "",
            "categories": "",
            "level": "1",
            "read_type": "public",
        }
        headers = {
            "Cookie": cookie_header,
            "User-Agent": USER_AGENT,
            "Referer": REFERER,
            "Origin": "https://editor.csdn.net",
            "Content-Type": "application/json;charset=UTF-8",
        }

        # 3. 调用 API
        try:
            resp = httpx.post(
                SAVE_ARTICLE_API,
                json=payload,
                headers=headers,
                timeout=self.timeout,
            )
        except httpx.TimeoutException:
            result["message"] = f"请求 CSDN 接口超时（{int(self.timeout)} 秒），请稍后重试。"
            return result
        except httpx.RequestError as e:
            result["message"] = f"网络请求失败：{e}"
            return result
        except Exception as e:
            result["message"] = f"发布过程出现异常：{e}"
            return result

        # 4. 未登录 / 登录态过期
        if resp.status_code in (401, 403):
            result["status"] = "login_required"
            result["message"] = (
                f"CSDN 登录态已失效（HTTP {resp.status_code}），"
                "请重新运行 login_csdn.py 登录。"
            )
            return result

        try:
            data = resp.json()
        except Exception:
            result["message"] = (
                f"CSDN 接口返回了非 JSON 内容（HTTP {resp.status_code}），"
                "可能是登录态失效或接口变更，请重新登录后重试。"
            )
            return result

        code = data.get("code")
        msg = data.get("message") or data.get("msg") or ""

        # 5. 成功：code==200 且返回 article_id
        article_id = (data.get("data") or {}).get("article_id")
        if code == 200 and article_id:
            if username:
                result["url"] = (
                    f"https://blog.csdn.net/{username}/article/details/{article_id}"
                )
            else:
                result["url"] = f"article_id={article_id}（未能从 Cookie 解析用户名）"
            note = ""
            if images:
                note = "注意：本地图片未上传，请确认正文图片为可访问的网络 URL。"
            if auto_publish:
                result["status"] = "published"
                result["message"] = f"CSDN 发布成功。{note}".strip()
            else:
                result["status"] = "draft"
                result["message"] = f"auto_publish=False，已保存为 CSDN 草稿。{note}".strip()
            return result

        # 6. 失败：判断是否登录态问题
        if "登录" in msg or "登陆" in msg or code in (401, 403):
            result["status"] = "login_required"
            result["message"] = (
                f"CSDN 提示需要重新登录（{msg or f'code={code}'}），"
                "请重新运行 login_csdn.py 登录。"
            )
            return result

        result["message"] = f"CSDN 发布失败：{msg or f'code={code}'}（HTTP {resp.status_code}）"
        return result

    # ------------------------------------------------------------------ #
    # 内部工具
    # ------------------------------------------------------------------ #
    def _load_cookies(self) -> Tuple[str, Optional[str], Optional[str]]:
        """读取 data/cookies/csdn.json 并转成 Cookie 请求头字符串。

        Returns:
            (cookie_header, username, err)
            err 为 None / 'not_configured' / 'login_required'
        """
        if not self.cookies_file.exists():
            return "", None, "not_configured"

        try:
            with open(self.cookies_file, "r", encoding="utf-8") as f:
                cookies = json.load(f)
        except Exception as e:
            print(f"CSDN Cookie 文件解析失败: {e}")
            return "", None, "login_required"

        if not isinstance(cookies, list) or not cookies:
            return "", None, "login_required"

        now_ts = time.time()
        pairs = []
        username = None
        expired_count = 0
        for c in cookies:
            name = c.get("name")
            value = c.get("value")
            if not name or not value or value == "undefined":
                continue
            expires = c.get("expires", -1)
            if expires and expires > 0 and expires < now_ts:
                expired_count += 1
                continue
            pairs.append(f"{name}={value}")
            if name == "UserName":
                # UserName cookie 值通常是 URL 编码的用户名
                try:
                    username = unquote(value)
                except Exception:
                    username = value

        if expired_count:
            print(f"警告: {expired_count} 条已过期的 CSDN Cookie 已被剔除，登录态可能失效。")
        if not pairs:
            return "", None, "login_required"
        return "; ".join(pairs), username, None
