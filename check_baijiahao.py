import json
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

COOKIES_FILE = Path(r"E:\Geo发布系统\geo-publisher-pro\data\cookies\huoxingtan_baijiahao.json")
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

    page.goto("https://baijiahao.baidu.com/builder/rc/edit?type=news", wait_until="domcontentloaded", timeout=30000)
    time.sleep(5)
    
    url = page.url
    title = page.title()
    
    # Check if logged in
    logged_in = "login" not in url.lower() and "pass" not in url.lower()
    
    # Check for key elements
    title_input = page.locator('.input-box[data-testid="news-title-input"] [contenteditable="true"]').count()
    editor_iframe = page.locator("iframe#ueditor_0").count()
    publish_btn = page.locator("button.cheetah-btn-primary:has-text(\"发布\")").count()
    
    print(f"URL: {url}")
    print(f"Title: {title}")
    print(f"Logged in: {logged_in}")
    print(f"Title input found: {title_input}")
    print(f"Editor iframe found: {editor_iframe}")
    print(f"Publish button found: {publish_btn}")
    
    # Check for any buttons with "发布" text
    all_buttons = page.evaluate("""() => {
        var btns = document.querySelectorAll("button");
        return Array.from(btns).map(b => b.textContent.trim()).filter(t => t.length > 0 && t.length < 20).slice(0, 20);
    }""")
    print(f"Buttons: {all_buttons}")
    
    browser.close()
