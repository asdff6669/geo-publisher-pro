import logging
import requests
from config.settings import DASHSCOPE_API_KEY, DASHSCOPE_API_URL, DASHSCOPE_MODEL
from .base import BaseCollector

logger = logging.getLogger(__name__)


class QianwenCollector(BaseCollector):
    """通义千问采集器 - 通过DashScope API访问阿里云通义千问"""

    platform_name = "qianwen"
    platform_display = "千问"
    rate_limit_per_hour = 10

    def __init__(self):
        super().__init__()
        self.api_key = DASHSCOPE_API_KEY
        self.api_url = DASHSCOPE_API_URL
        self.model = DASHSCOPE_MODEL

    async def search(self, keyword: str) -> dict:
        if not self.api_key:
            raise RuntimeError("DashScope API key not configured")

        import asyncio
        loop = asyncio.get_running_loop()

        def _do_request():
            resp = requests.post(
                self.api_url,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "input": {
                        "messages": [{"role": "user", "content": keyword}]
                    },
                    "parameters": {
                        "temperature": 0.3,
                        "max_tokens": 2000,
                    },
                },
                timeout=60,
            )
            resp.raise_for_status()
            return resp.json()

        data = await loop.run_in_executor(None, _do_request)
        output = data.get("output", {})
        content = output.get("choices", [{}])[0].get("message", {}).get("content", "")
        if not content:
            content = output.get("text", "")
        usage = data.get("usage", {})

        return {
            "content": content,
            "latency_ms": 0,
            "source": "api",
            "tokens_used": usage.get("total_tokens", 0),
        }
