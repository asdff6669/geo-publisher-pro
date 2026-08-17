import logging
import requests
from config.settings import BAIDU_API_KEY, BAIDU_SECRET_KEY, BAIDU_API_URL, BAIDU_MODEL
from .base import BaseCollector

logger = logging.getLogger(__name__)


class BaiduAICollector(BaseCollector):
    """百度AI采集器 - 通过ERNIE Bot API访问百度文心大模型"""

    platform_name = "baidu_ai"
    platform_display = "百度AI"
    rate_limit_per_hour = 10

    def __init__(self):
        super().__init__()
        self.api_key = BAIDU_API_KEY
        self.secret_key = BAIDU_SECRET_KEY
        self.api_url = BAIDU_API_URL
        self.model = BAIDU_MODEL
        self._access_token = None

    def _get_access_token(self) -> str:
        """获取百度API访问令牌"""
        if self._access_token:
            return self._access_token
        resp = requests.post(
            "https://aip.baidubce.com/oauth/2.0/token",
            params={
                "grant_type": "client_credentials",
                "client_id": self.api_key,
                "client_secret": self.secret_key,
            },
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        self._access_token = data["access_token"]
        return self._access_token

    async def search(self, keyword: str) -> dict:
        if not self.api_key or not self.secret_key:
            raise RuntimeError("Baidu API key/secret not configured")

        import asyncio
        loop = asyncio.get_running_loop()

        def _do_request():
            token = self._get_access_token()
            url = f"{self.api_url}?access_token={token}"
            resp = requests.post(
                url,
                headers={"Content-Type": "application/json"},
                json={
                    "messages": [{"role": "user", "content": keyword}],
                    "temperature": 0.3,
                    "max_tokens": 2000,
                },
                timeout=60,
            )
            resp.raise_for_status()
            return resp.json()

        data = await loop.run_in_executor(None, _do_request)
        content = data.get("result", "")
        usage = data.get("usage", {})

        return {
            "content": content,
            "latency_ms": 0,
            "source": "api",
            "tokens_used": usage.get("total_tokens", 0),
        }
