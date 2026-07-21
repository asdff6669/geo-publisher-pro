#!/usr/bin/env python3
"""搜狐号一键登录脚本 - 打开搜狐号后台，登录成功后保存 Cookie 到 data/cookies/sohu.json"""
import json
import time
import sys
from pathlib import Path

# Add project to path
PROJECT_DIR = Path(__file__).parent
sys.path.insert(0, str(PROJECT_DIR))

from playwright.sync_api import sync_playwright
from config.settings import COOKIES_DIR

COOKIES_FILE = COOKIES_DIR / "sohu.json"
HOME_URL = "https://mp.sohu.com/"
ARTICLE_URL = "https://mp.sohu.com/mpfe/v4/main/news/article"


def _looks_logged_in(page) -> bool:
    """判定是否已进入搜狐号后台（未跳转到登录页即为基本可用）。"""
    url = page.url.lower()
    if "login" in url or "passport" in url or "register" in url:
        return False
    # 后台页面常见元素（任一中招即认为已登录）
    try:
        if page.locator('text=发布, text=写文章, text=内容管理, [class*="avatar"], [class*="user"]').first.count() > 0:
            return True
    except Exception:
        pass
    # 没有登录输入框且仍在 mp.sohu.com 域名下，视为已登录
    try:
        if "mp.sohu.com" in url and page.locator('input[type="password"]').count() == 0:
            return True
    except Exception:
        pass
    return False


def main():
    print()
    print("╭──────────────────────────────────────────╮")
    print("│         搜狐号登录助手 v1.0               │")
    print("╰──────────────────────────────────────────╯")
    print()
    print("📋 使用说明：")
    print("   1. 会打开一个独立的浏览器窗口（搜狐号后台 mp.sohu.com）")
    print("   2. 请在浏览器中完成搜狐号登录（扫码或账号密码）")
    print("   3. 登录成功后系统会自动保存 Cookie")
    print("   4. 成功后即可在 GEO 发布系统中发布文章到搜狐号")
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

        print("[1/4] 正在打开搜狐号后台...")
        try:
            page.goto(HOME_URL, wait_until="domcontentloaded", timeout=60000)
        except Exception as e:
            print(f"   ⚠️ 页面加载异常（{e}），继续等待...")
        time.sleep(3)

        if _looks_logged_in(page):
            print("[2/4] 检测到已登录状态！")
            already_logged_in = True
        else:
            print("[2/4] 请在浏览器中登录你的搜狐号账号...")
            print()
            print("   ⏳ 等待登录中（最多10分钟）...")
            already_logged_in = False
            start = time.time()
            while time.time() - start < 600:
                time.sleep(5)
                try:
                    if _looks_logged_in(page):
                        print()
                        print("   ✅ 登录成功！")
                        already_logged_in = True
                        break
                except Exception:
                    pass
                elapsed = int(time.time() - start)
                if elapsed > 0 and elapsed % 60 == 0:
                    print(f"   ⏳ 已等待 {elapsed // 60} 分钟...")

        if not already_logged_in:
            print()
            print("❌ 登录超时，请重新运行此脚本")
            browser.close()
            return False

        # 保存 Cookie
        print("[3/4] 正在保存 Cookie...")
        cookies = context.cookies()
        with open(COOKIES_FILE, "w", encoding="utf-8") as f:
            json.dump(cookies, f, ensure_ascii=False, indent=2)
        print(f"   ✅ 已保存 {len(cookies)} 个 Cookie")
        print(f"   📁 路径: {COOKIES_FILE}")

        # 验证：尝试打开发布页
        print("[4/4] 正在验证 Cookie 有效性（打开图文发布页）...")
        page2 = context.new_page()
        try:
            page2.goto(ARTICLE_URL, wait_until="domcontentloaded", timeout=60000)
            time.sleep(5)
        except Exception as e:
            print(f"   ⚠️ 发布页加载异常（{e}）")

        if _looks_logged_in(page2):
            print("   ✅ Cookie 验证成功！")
            print()
            print("╭──────────────────────────────────────────╮")
            print("│  🎉 完成！现在可以在 GEO 发布系统发搜狐号了 │")
            print("╰──────────────────────────────────────────╯")
            print()
            print("⚠️ 提醒：publishers/sohu.py 中的编辑器选择器为预估值，")
            print("   首次发布前请对照实际编辑器 DOM 校准文件顶部 SEL_* 常量。")
            success = True
        else:
            print("   ⚠️ Cookie 可能需要重新登录（请重跑本脚本）")
            success = False

        page2.close()
        time.sleep(2)
        browser.close()
        return success


if __name__ == "__main__":
    success = main()
    input("\n按回车键退出...")
    sys.exit(0 if success else 1)
