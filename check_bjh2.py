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

    page.goto("https://baijiahao.baidu.com/builder/rc/edit?type=news", wait_until="networkidle", timeout=60000)
    time.sleep(3)
    
    url = page.url
    title = page.title()
    logged_in = "login" not in url.lower() and "pass" not in url.lower()
    
    title_input = page.locator('.input-box[data-testid="news-title-input"] [contenteditable="true"]').count()
    editor_iframe = page.locator("iframe#ueditor_0").count()
    
    print(f"URL: {url}")
    print(f"Title: {title}")
    print(f"Logged in: {logged_in}")
    print(f"Title input: {title_input}")
    print(f"Editor iframe: {editor_iframe}")
    
    # Check for iframes
    iframes = page.evaluate("""() => {
        var iframes = document.querySelectorAll("iframe");
        return Array.from(iframes).map(f => ({id: f.id, cls: f.className.substring(0, 50), src: f.src.substring(0, 80)}));
    }""")
    print(f"Iframes: {json.dumps(iframes, ensure_ascii=False)}")
    
    # Check for contenteditable
    editables = page.evaluate("""() => {
        var els = document.querySelectorAll("[contenteditable='true']");
        return Array.from(els).map(e => ({tag: e.tagName, cls: e.className.substring(0, 50), id: e.id}));
    }""")
    print(f"Editables: {json.dumps(editables, ensure_ascii=False)}")
    
    # Check buttons
    btns = page.evaluate("""() => {
        var btns = document.querySelectorAll("button");
        return Array.from(btns).map(b => ({cls: (b.className || '').substring(0, 50), text: b.textContent.trim().substring(0, 20)})).filter(b => b.text);
    }""")
    print(f"Buttons: {json.dumps(btns, ensure_ascii=False)}")
    
    # Take screenshot
    page.screenshot(path=r"E:\Geo发布系统\geo-publisher-pro\data\bjh_page.png")
    print("Screenshot saved")

    browser.close()
