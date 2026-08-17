import asyncio
import logging
import time
from typing import Dict, Optional
from pathlib import Path
from .base import BaseCollector
from config.settings import DATA_DIR

logger = logging.getLogger(__name__)

YUANBAO_URL = "https://yuanbao.tencent.com"
YUANBAO_COOKIE_PATH = DATA_DIR / "cookies" / "yuanbao_state.json"


class YuanbaoCollector(BaseCollector):
    """腾讯元宝采集器 - 通过Playwright浏览器自动化访问腾讯元宝"""

    platform_name = "yuanbao"
    platform_display = "腾讯元宝"
    rate_limit_per_hour = 6

    def __init__(self):
        super().__init__()
        self._browser = None
        self._playwright = None

    async def _ensure_browser(self):
        if self._browser is not None:
            return
        from playwright.async_api import async_playwright
        self._playwright = await async_playwright().start()
        launch_args = {
            "headless": True,
            "args": [
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
            ],
        }
        storage_state = self._load_cookies()
        if storage_state:
            self._browser = await self._playwright.chromium.launch(**launch_args)
            self._context = await self._browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                storage_state=storage_state,
                viewport={"width": 1280, "height": 800},
            )
        else:
            self._browser = await self._playwright.chromium.launch(**launch_args)
            self._context = await self._browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                viewport={"width": 1280, "height": 800},
            )

    async def search(self, keyword: str) -> dict:
        await self._ensure_browser()
        page = await self._context.new_page()
        try:
            await page.goto(YUANBAO_URL, wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_timeout(2000)

            input_selectors = [
                'textarea[placeholder*="输入"]',
                'textarea[placeholder*="提问"]',
                'textarea[placeholder*="想"]',
                'textarea',
                'div[contenteditable="true"]',
                'input[type="text"]',
            ]
            input_box = None
            for sel in input_selectors:
                try:
                    input_box = await page.wait_for_selector(sel, timeout=3000)
                    if input_box:
                        break
                except Exception:
                    continue

            if not input_box:
                raise RuntimeError("Could not find input box on Yuanbao page")

            await input_box.click()
            await input_box.fill(keyword)
            await page.wait_for_timeout(500)
            await page.keyboard.press("Enter")

            content = ""
            for wait_ms in [3000, 5000, 5000, 5000]:
                await page.wait_for_timeout(wait_ms)
                content = await page.evaluate("""() => {
                    const selectors = [
                        '.markdown-body',
                        '.answer-content',
                        '.chat-content',
                        '.reply-content',
                        '[class*="answer"]',
                        '[class*="message"]',
                        '[class*="response"]',
                        '[class*="markdown"]',
                    ];
                    for (const sel of selectors) {
                        const el = document.querySelector(sel);
                        if (el && el.innerText.trim().length > 20) {
                            return el.innerText.trim();
                        }
                    }
                    return '';
                }""")
                if content and len(content) > 50:
                    break

            if not content:
                logger.warning("[yuanbao] failed to extract answer content")
                return {
                    "content": "",
                    "latency_ms": 0,
                    "source": "playwright",
                    "found": False,
                    "error": "extract_failed",
                }

            return {
                "content": content,
                "latency_ms": 0,
                "source": "playwright",
            }
        finally:
            await page.close()

    async def close(self):
        if self._browser:
            await self._browser.close()
            self._browser = None
        if self._playwright:
            await self._playwright.stop()
            self._playwright = None

    def _load_cookies(self) -> Optional[dict]:
        if YUANBAO_COOKIE_PATH.exists():
            try:
                import json
                with open(str(YUANBAO_COOKIE_PATH), "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Failed to load yuanbao cookies: {e}")
        return None
