import asyncio
import time
import logging
from abc import ABC, abstractmethod
from typing import Dict, Optional
from collections import defaultdict
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class BaseCollector(ABC):
    platform_name: str = ""
    platform_display: str = ""
    rate_limit_per_hour: int = 10

    def __init__(self):
        self._request_times: Dict[str, list] = defaultdict(list)

    @abstractmethod
    async def search(self, keyword: str) -> dict:
        pass

    async def search_with_retry(self, keyword: str, max_retries: int = 3) -> dict:
        for attempt in range(max_retries):
            try:
                await self._check_rate_limit()
                start = time.time()
                result = await self.search(keyword)
                elapsed_ms = int((time.time() - start) * 1000)
                result.setdefault("latency_ms", elapsed_ms)
                self._record_request()
                return result
            except Exception as e:
                logger.warning(
                    f"[{self.platform_name}] search failed (attempt {attempt + 1}/{max_retries}): {e}"
                )
                if attempt == max_retries - 1:
                    raise RuntimeError(
                        f"{self.platform_name} search failed after {max_retries} retries: {e}"
                    )
                wait = 2 ** attempt
                await asyncio.sleep(wait)

    async def _check_rate_limit(self):
        now = datetime.now()
        key = self.platform_name
        cutoff = now - timedelta(hours=1)
        self._request_times[key] = [
            t for t in self._request_times[key] if t > cutoff
        ]
        if len(self._request_times[key]) >= self.rate_limit_per_hour:
            oldest = self._request_times[key][0]
            wait_sec = (oldest + timedelta(hours=1) - now).total_seconds()
            if wait_sec > 0:
                logger.info(
                    f"[{self.platform_name}] rate limit reached, waiting {wait_sec:.0f}s"
                )
                await asyncio.sleep(wait_sec)

    def _record_request(self):
        self._request_times[self.platform_name].append(datetime.now())
