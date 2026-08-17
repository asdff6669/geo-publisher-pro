import json
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

COOKIES_FILE = Path(r"E:\Geo发布系统\geo-publisher-pro\data\cookies\huoxingtan_csdn.json")
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

with open(COOKIES_FILE, "r", encoding="utf-8") as f:
    cookies = json.load(f)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(
        viewport={"width": 1920, "height": 1080},
        locale="zh-CN",
        user_agent=USER_AGENT,
    )
    context.add_cookies(cookies)
    page = context.new_page()

    # Check the user blog page
    page.goto("https://blog.csdn.net/m0_59856609?type=blog", wait_until="domcontentloaded", timeout=30000)
    time.sleep(3)
    
    body_text = page.evaluate("() => document.body.innerText.substring(0, 1000)")
    print(f"Blog page content:\n{body_text}")
    
    # Also check the article management page
    page.goto("https://mp.csdn.net/mp_blog/manage/article", wait_until="domcontentloaded", timeout=30000)
    time.sleep(3)
    
    body_text2 = page.evaluate("() => document.body.innerText.substring(0, 1500)")
    print(f"\n\nArticle management page:\n{body_text2}")

    browser.close()
