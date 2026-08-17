"""CSDN 发布器 - 通过直接调用 CSDN API 发布文章

CSDN 的 blog-console-api 被 WAF(openresty) 拦截，直接 httpx 调用会 403。
本方案通过 Playwright 在浏览器环境中执行 fetch()，利用已有的 Cookie 和
WAF 签名算法（HMAC-SHA256）直接调用 CSDN API。

WAF 签名算法：
  - appKey: 203803574
  - appSecret: 9znpamsyl2c7cdrr9sas0le9vbc3r6ba
  - 签名内容: method\\naccept\\n\\ncontentType\\nndate\\n{sorted x-ca-* headers}\\n{urlPath}
  - 签名: Base64(HMAC-SHA256(signContent, appSecret))

Cookie 获取：运行项目根目录 login_csdn.py 手动登录一次，
Cookie 会保存到 data/cookies/{client_id}_csdn.json。
"""
import base64
import hashlib
import hmac
import json
import time
import uuid
from typing import Dict, List, Optional, Tuple
from urllib.parse import unquote, urlparse, parse_qs, urlencode

from playwright.sync_api import sync_playwright

from config.settings import COOKIES_DIR

try:
    from core.account_manager import AccountManager
except ImportError:
    AccountManager = None

# CSDN WAF 配置
CSDN_APP_KEY = "203803574"
CSDN_APP_SECRET = "9znpamsyl2c7cdrr9sas0le9vbc3r6ba"
CSDN_API_BASE = "https://bizapi.csdn.net"
SAVE_ARTICLE_URL = f"{CSDN_API_BASE}/blog-console-api/v3/mdeditor/saveArticle"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def _generate_nonce() -> str:
    """生成 UUID v4 作为 nonce"""
    return str(uuid.uuid4())


def _compute_signature(
    method: str,
    url_path: str,
    accept: str,
    content_type: str,
    nonce: str,
    timestamp: str,
    app_secret: str,
) -> str:
    """
    计算 CSDN WAF 签名。

    签名内容格式：
        {method}\\n
        {accept}\\n
        \\n
        {contentType}\\n
        \\n
        x-ca-key:{appKey}\\n
        x-ca-nonce:{nonce}\\n
        x-ca-timestamp:{timestamp}\\n
        {urlPath}
    """
    sign_parts = [
        method.upper(),
        accept,
        "",
        content_type,
        "",
        f"x-ca-key:{CSDN_APP_KEY}",
        f"x-ca-nonce:{nonce}",
        f"x-ca-timestamp:{timestamp}",
        url_path,
    ]
    sign_str = "\n".join(sign_parts)

    signature = hmac.new(
        app_secret.encode("utf-8"),
        sign_str.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    return base64.b64encode(signature).decode("utf-8")


def _get_url_path(url: str) -> str:
    """从完整 URL 中提取路径部分（去掉域名）"""
    parsed = urlparse(url)
    path = parsed.path
    if parsed.query:
        path += "?" + parsed.query
    return path


class CsdnPublisher:
    """CSDN 博客发布器（直接 API 调用方式）。

    publish() 返回 dict，约定与 BaijiahaoPublisher 一致：
        status:   published / draft / failed / login_required / not_configured
        message:  中文友好提示
        url:      文章链接（成功时）
        time:     %Y-%m-%d %H:%M:%S
    """

    def __init__(self, timeout: float = 30.0, client_id=None):
        if AccountManager is not None:
            self.cookies_file = AccountManager().get_cookies_path(client_id, 'csdn')
        else:
            self.cookies_file = COOKIES_DIR / "csdn.json"
        self.client_id = client_id
        self.timeout = timeout

    def publish(
        self,
        title: str,
        content: str,
        tags: List[str],
        images: List[str] = None,
        auto_publish: bool = True,
    ) -> Dict:
        result = {
            "platform": "csdn",
            "title": title,
            "status": "failed",
            "url": "",
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        }

        raw_cookies, username, err = self._load_raw_cookies()
        if err == "not_configured":
            result["status"] = "not_configured"
            result["message"] = "未找到 CSDN Cookie 文件。请先运行 login_csdn.py 完成登录后再发布。"
            return result
        if err == "login_required" or not raw_cookies:
            result["status"] = "login_required"
            result["message"] = "CSDN Cookie 为空或已全部过期，请重新运行 login_csdn.py 登录。"
            return result

        try:
            pub_result = self._publish_via_api(raw_cookies, title, content, tags, auto_publish)
        except Exception as e:
            result["message"] = f"CSDN 发布异常: {e}"
            return result

        if pub_result.get("login_required"):
            result["status"] = "login_required"
            result["message"] = pub_result.get("message", "CSDN 登录态已失效，请重新登录。")
            return result

        if pub_result.get("success"):
            article_id = pub_result.get("article_id", "")
            article_url = pub_result.get("url", "")
            if not article_url and article_id:
                article_url = f"https://mp.csdn.net/mp_blog/creation/success/{article_id}"
            result["url"] = article_url
            note = ""
            if images:
                note = "注意：本地图片未上传，请确认正文图片为可访问的网络 URL。"
            if auto_publish:
                result["status"] = "published"
                result["message"] = f"CSDN 发布成功。{note}".strip()
            else:
                result["status"] = "draft"
                result["message"] = f"已保存为 CSDN 草稿。{note}".strip()
        else:
            result["message"] = pub_result.get("message", "CSDN 发布失败，未知原因。")

        return result

    def _publish_via_api(
        self, raw_cookies: list, title: str, content: str, tags: List[str], auto_publish: bool
    ) -> dict:
        """通过 Playwright 在浏览器环境中调用 CSDN API 发布文章"""
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": 1920, "height": 1080},
                locale="zh-CN",
                user_agent=USER_AGENT,
            )
            context.add_cookies(raw_cookies)
            page = context.new_page()

            try:
                # 先打开编辑器页面让浏览器获得正确的 Cookie 域
                page.goto("https://editor.csdn.net/md?not_checkout=1", wait_until="domcontentloaded", timeout=30000)
                time.sleep(3)

                # 检查是否被重定向到登录页
                if "passport.csdn.net" in page.url or "login" in page.url.lower():
                    return {"login_required": True, "message": "Cookie 已失效，被重定向到登录页"}

                # 在浏览器环境中执行 API 调用
                result = self._call_publish_api(page, title, content, tags, auto_publish)
                return result
            finally:
                browser.close()

    def _call_publish_api(
        self, page, title: str, content: str, tags: List[str], auto_publish: bool
    ) -> dict:
        """在浏览器页面环境中执行 fetch 调用 CSDN API"""

        # 准备参数
        tag_str = ",".join(tags[:5]) if tags else ""
        pub_status = "publish" if auto_publish else "draft"
        status_code = 0 if auto_publish else 2  # 0=发布, 2=草稿

        # 将参数传递给页面
        api_params = {
            "title": title,
            "content": content,
            "tags": tag_str,
            "pubStatus": pub_status,
            "status": status_code,
        }

        result = page.evaluate("""(params) => {
            var appKey = "203803574";
            var appSecret = "9znpamsyl2c7cdrr9sas0le9vbc3r6ba";
            var apiUrl = "https://bizapi.csdn.net/blog-console-api/v3/mdeditor/saveArticle";
            
            function generateNonce() {
                return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, function(c) {
                    var r = Math.random() * 16 | 0;
                    return (c === "x" ? r : (r & 3 | 8)).toString(16);
                });
            }
            
            async function computeSignature(method, urlPath, accept, contentType, nonce, timestamp, appSecret) {
                var signParts = [
                    method.toUpperCase(),
                    accept,
                    "",
                    contentType,
                    "",
                    "x-ca-key:" + appKey,
                    "x-ca-nonce:" + nonce,
                    "x-ca-timestamp:" + timestamp,
                    urlPath
                ];
                var signStr = signParts.join("\\n");
                
                var encoder = new TextEncoder();
                var keyData = encoder.encode(appSecret);
                var msgData = encoder.encode(signStr);
                
                var key = await crypto.subtle.importKey(
                    "raw", keyData, {name: "HMAC", hash: "SHA-256"}, false, ["sign"]
                );
                var signature = await crypto.subtle.sign("HMAC", key, msgData);
                var hashArray = Array.from(new Uint8Array(signature));
                return btoa(String.fromCharCode.apply(null, hashArray));
            }
            
            // 获取 URL 路径
            function getUrlPath(url) {
                var a = document.createElement("a");
                a.href = url;
                var path = a.pathname;
                if (a.search) path += a.search;
                return path;
            }
            
            async function doPublish() {
                var nonce = generateNonce();
                var timestamp = Date.now().toString();
                var urlPath = getUrlPath(apiUrl);
                
                var signature = await computeSignature(
                    "POST", urlPath, "application/json", "application/json",
                    nonce, timestamp, appSecret
                );
                
                var headers = {
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "X-Ca-Key": appKey,
                    "X-Ca-Nonce": nonce,
                    "X-Ca-Timestamp": timestamp,
                    "X-Ca-Signature": signature,
                    "X-Ca-Signature-Headers": "x-ca-key,x-ca-nonce,x-ca-timestamp"
                };
                
                var body = {
                    id: "",
                    title: params.title,
                    markdowncontent: params.content,
                    content: params.content.replace(/\\n/g, "<br>"),
                    readType: "public",
                    level: 0,
                    tags: params.tags,
                    status: params.status,
                    categories: "",
                    type: "original",
                    original_link: "",
                    authorized_status: false,
                    Description: "",
                    resource_url: "",
                    not_auto_saved: "1",
                    source: "pc_mdeditor",
                    cover_images: [],
                    cover_type: 0,
                    is_new: 1,
                    vote_id: 0,
                    resource_id: "",
                    pubStatus: params.pubStatus,
                    creation_statement: 0
                };
                
                try {
                    var resp = await fetch(apiUrl, {
                        method: "POST",
                        headers: headers,
                        credentials: "include",
                        body: JSON.stringify(body)
                    });
                    
                    var text = await resp.text();
                    try {
                        var data = JSON.parse(text);
                        return {status: resp.status, data: data};
                    } catch(e) {
                        return {status: resp.status, raw: text.substring(0, 500)};
                    }
                } catch(e) {
                    return {error: e.message};
                }
            }
            
            return doPublish();
        }""", api_params)

        if result.get("error"):
            return {"success": False, "message": f"API 调用失败: {result['error']}"}

        if result.get("raw"):
            # 非 JSON 响应（可能是 HTML 错误页）
            return {"success": False, "message": f"API 返回非 JSON 响应: {result['raw'][:200]}"}

        resp_status = result.get("status", 0)
        data = result.get("data", {})

        if resp_status == 200 and data.get("code") == 200:
            article_id = data.get("data", {}).get("id", "")
            return {
                "success": True,
                "article_id": article_id,
                "url": f"https://mp.csdn.net/mp_blog/creation/success/{article_id}" if article_id else "",
            }

        if resp_status == 401:
            return {"login_required": True, "message": "登录态已失效，请重新登录"}

        # 其他错误
        msg = data.get("msg", "") or data.get("message", "") or f"HTTP {resp_status}"
        return {"success": False, "message": f"CSDN API 错误: {msg}"}

    def _load_raw_cookies(self) -> Tuple[list, Optional[str], Optional[str]]:
        if not self.cookies_file.exists():
            return [], None, "not_configured"

        try:
            with open(self.cookies_file, "r", encoding="utf-8") as f:
                cookies = json.load(f)
        except Exception as e:
            print(f"CSDN Cookie 文件解析失败: {e}")
            return [], None, "login_required"

        if not isinstance(cookies, list) or not cookies:
            return [], None, "login_required"

        now_ts = time.time()
        valid = []
        username = None
        expired_count = 0
        for c in cookies:
            name = c.get("name")
            value = c.get("value")
            if not name or not value or value == "undefined":
                continue
            expires = c.get("expires", -1)
            if expires and isinstance(expires, (int, float)) and expires > 0 and expires < now_ts:
                expired_count += 1
                continue
            valid.append(c)
            if name == "UserName":
                try:
                    username = unquote(value)
                except Exception:
                    username = value

        if expired_count:
            print(f"警告: {expired_count} 条已过期 CSDN Cookie 已被剔除。")
        if not valid:
            return [], None, "login_required"
        return valid, username, None
