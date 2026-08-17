import logging
import requests
from config.settings import XUNFEI_API_KEY, XUNFEI_API_SECRET, XUNFEI_API_URL, XUNFEI_MODEL
from .base import BaseCollector

logger = logging.getLogger(__name__)


class XunfeiCollector(BaseCollector):
    """讯飞星火采集器 - 通过Spark API访问科大讯飞星火大模型"""

    platform_name = "xunfei"
    platform_display = "讯飞星火"
    rate_limit_per_hour = 10

    def __init__(self):
        super().__init__()
        self.api_key = XUNFEI_API_KEY
        self.api_secret = XUNFEI_API_SECRET
        self.api_url = XUNFEI_API_URL
        self.model = XUNFEI_MODEL

    async def search(self, keyword: str) -> dict:
        if not self.api_key:
            raise RuntimeError("Xunfei API key not configured")

        import asyncio
        loop = asyncio.get_running_loop()

        def _do_request():
            resp = requests.post(
                self.api_url,
                headers={
                    "Authorization": f"Bearer {self.api_key}:{self.api_secret}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "messages": [{"role": "user", "content": keyword}],
                    "temperature": 0.3,
                    "max_tokens": 2000,
                },
                timeout=60,
            )
            resp.raise_for_status()
            return resp.json()

        data = await loop.run_in_executor(None, _do_request)
        content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
        usage = data.get("usage", {})

        return {
            "content": content,
            "latency_ms": 0,
            "source": "api",
            "tokens_used": usage.get("total_tokens", 0),
        }
