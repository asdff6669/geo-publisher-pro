#!/usr/bin/env python3
"""百家号一键登录脚本 - 使用 GEO Publisher 内置的登录逻辑"""
import json
import time
import sys
from pathlib import Path

# Add project to path
PROJECT_DIR = Path(__file__).parent
sys.path.insert(0, str(PROJECT_DIR))

from playwright.sync_api import sync_playwright
from config.settings import COOKIES_DIR

COOKIES_FILE = COOKIES_DIR / "baijiahao.json"
PUBLISH_URL = "https://baijiahao.baidu.com/builder/article/edit"
HOME_URL = "https://baijiahao.baidu.com/builder/rc/home"

def main():
    print()
    print("╭──────────────────────────────────────────╮")
    print("│         百家号登录助手 v1.0               │")
    print("╰──────────────────────────────────────────╯")
    print()
    print("📋 使用说明：")
    print("   1. 会打开一个独立的浏览器窗口")
    print("   2. 请在浏览器中完成百家号登录")
    print("   3. 登录成功后系统会自动保存 Cookie")
    print("   4. 成功后即可在 GEO 发布系统中发布文章")
    print()
    
    COOKIES_DIR.mkdir(parents=True, exist_ok=True)
    
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=False,
            args=["--start-maximized"]
        )
        context = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            locale="zh-CN"
        )
        page = context.new_page()
        
        # Go to Baijiahao
        print("[1/4] 正在打开百家号首页...")
        page.goto(HOME_URL, wait_until="domcontentloaded", timeout=60000)
        time.sleep(2)
        
        current_url = page.url
        already_logged_in = "login" not in current_url.lower() and "pass" not in current_url.lower()
        
        if already_logged_in:
            print("[2/4] 检测到已登录状态！")
        else:
            print("[2/4] 请在浏览器中登录你的百家号账号...")
            print()
            print("   ⏳ 等待登录中（最多10分钟）...")
            
            # Wait for login
            start = time.time()
            while time.time() - start < 600:
                time.sleep(5)
                try:
                    new_url = page.url
                    if "login" not in new_url.lower() and "pass" not in new_url.lower():
                        # Verify by checking for logged-in elements
                        if page.locator("text=发布作品").count() > 0:
                            print()
                            print("   ✅ 登录成功！")
                            already_logged_in = True
                            break
                except:
                    pass
                
                elapsed = int(time.time() - start)
                if elapsed > 0 and elapsed % 60 == 0:
                    print(f"   ⏳ 已等待 {elapsed//60} 分钟...")
        
        if not already_logged_in:
            print()
            print("❌ 登录超时，请重新运行此脚本")
            browser.close()
            return False
        
        # Save cookies
        print("[3/4] 正在保存 Cookie...")
        cookies = context.cookies()
        
        with open(COOKIES_FILE, "w", encoding="utf-8") as f:
            json.dump(cookies, f, ensure_ascii=False, indent=2)
        
        print(f"   ✅ 已保存 {len(cookies)} 个 Cookie")
        print(f"   📁 路径: {COOKIES_FILE}")
        
        # Verify
        print("[4/4] 正在验证 Cookie 有效性...")
        page2 = context.new_page()
        page2.goto(HOME_URL, wait_until="domcontentloaded", timeout=30000)
        time.sleep(3)
        
        if page2.locator("text=发布作品").count() > 0 or "login" not in page2.url.lower():
            print("   ✅ Cookie 验证成功！")
            print()
            print("╭──────────────────────────────────────────╮")
            print("│  🎉 完成！现在可以返回 GEO 发布系统发文章了 │")
            print("╰──────────────────────────────────────────╯")
            success = True
        else:
            print("   ⚠️ Cookie 可能需要重新登录")
            success = False
        
        page2.close()
        time.sleep(2)
        browser.close()
        
        return success

if __name__ == "__main__":
    success = main()
    input("\n按回车键退出...")
    sys.exit(0 if success else 1)
