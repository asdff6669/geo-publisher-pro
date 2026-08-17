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

    # Get the full page HTML structure
    body_html = page.evaluate("() => document.body.innerHTML.substring(0, 5000)")
    print(f"Page HTML (first 5000 chars):\n{body_html}")
    
    # Check for iframes
    iframes = page.evaluate("""() => {
        var iframes = document.querySelectorAll("iframe");
        return Array.from(iframes).map(f => ({id: f.id, class: f.className, src: f.src.substring(0, 100)}));
    }""")
    print(f"\nIframes: {json.dumps(iframes, ensure_ascii=False, indent=2)}")
    
    # Check for contenteditable elements
    editables = page.evaluate("""() => {
        var els = document.querySelectorAll("[contenteditable='true']");
        return Array.from(els).map(e => ({tag: e.tagName, class: e.className.substring(0, 50), id: e.id, text: e.textContent.substring(0, 30)}));
    }""")
    print(f"\nContenteditable elements: {json.dumps(editables, ensure_ascii=False, indent=2)}")
    
    # Check for all buttons
    all_btns = page.evaluate("""() => {
        var btns = document.querySelectorAll("button, [role='button'], a.btn, .btn");
        return Array.from(btns).map(b => ({
            tag: b.tagName,
            class: (b.className || '').substring(0, 60),
            text: b.textContent.trim().substring(0, 30),
            id: b.id
        })).filter(b => b.text.length > 0);
    }""")
    print(f"\nAll buttons: {json.dumps(all_btns, ensure_ascii=False, indent=2)}")

    browser.close()
