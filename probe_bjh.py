# -*- coding: utf-8 -*-
"""轻量探测百家号编辑器是否解除限流：开编辑页轮询标题框真实宽度。"""
import asyncio
import json
import sys

from playwright.async_api import async_playwright

COOKIES = r"E:\Geo发布系统\geo-publisher-pro\data\cookies\baijiahao.json"
EDIT_URL = "https://baijiahao.baidu.com/builder/rc/edit?type=news"


async def main():
    with open(COOKIES, "r", encoding="utf-8") as f:
        cookies = json.load(f)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        ctx = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        )
        await ctx.add_cookies(cookies)
        page = await ctx.new_page()
        await page.goto(EDIT_URL, wait_until="domcontentloaded", timeout=60000)
        ok = False
        for _ in range(24):  # 最长 60s
            await page.wait_for_timeout(2500)
            el = await page.query_selector('[data-testid="news-title-input"] [contenteditable="true"]')
            if el:
                box = await el.bounding_box()
                if box and box.get("width", 0) > 100:
                    ok = True
                    break
        body = await page.inner_text("body")
        limited = ("验证" in body and "滑" in body) or "captcha" in (page.url or "") or "操作频繁" in body
        print(json.dumps({"recovered": ok, "limit_sign": limited, "url": page.url}, ensure_ascii=False))
        await browser.close()


asyncio.run(main())
