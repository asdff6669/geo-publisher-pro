import logging
import requests
from typing import Dict
from config.settings import DEEPSEEK_API_KEY, DEEPSEEK_API_URL
from .base import BaseCollector

logger = logging.getLogger(__name__)


class DeepSeekCollector(BaseCollector):
    platform_name = "deepseek"
    platform_display = "DeepSeek"
    rate_limit_per_hour = 10

    def __init__(self):
        super().__init__()
        self.api_key = DEEPSEEK_API_KEY
        self.api_url = DEEPSEEK_API_URL

    async def search(self, keyword: str) -> dict:
        if not self.api_key:
            raise RuntimeError("DeepSeek API key not configured")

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
                    "model": "deepseek-chat",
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
