#!/usr/bin/env python3
"""CSDN 一键登录脚本 - 手动登录后自动保存 Cookie

用法：
    python login_csdn.py

流程：
    1. 打开有头浏览器，进入 CSDN 登录页（passport.csdn.net/login）
    2. 在浏览器中手动完成登录（扫码或账号密码均可）
    3. 脚本轮询检测登录成功（URL 跳转或出现 UserToken/UserName Cookie）
    4. 自动保存 Cookie 到 data/cookies/csdn.json（与百家号 cookie 文件格式相同）
    5. 之后 GEO 发布系统的 CsdnPublisher 即可通过内部 API 发文
"""
import json
import time
import sys
from pathlib import Path

# Add project to path
PROJECT_DIR = Path(__file__).parent
sys.path.insert(0, str(PROJECT_DIR))

from playwright.sync_api import sync_playwright
from config.settings import COOKIES_DIR

COOKIES_FILE = COOKIES_DIR / "csdn.json"
LOGIN_URL = "https://passport.csdn.net/login"
HOME_URL = "https://www.csdn.net/"
# 登录成功后 CSDN 会种下这些 Cookie，用来判定登录态
LOGIN_COOKIE_NAMES = ("UserToken", "UserName", "uuid_tt_dd")


def _has_login_cookies(context) -> bool:
    """检测浏览器上下文中是否已出现 CSDN 登录态 Cookie。"""
    try:
        cookies = context.cookies()
    except Exception:
        return False
    names = {c.get("name") for c in cookies}
    return "UserToken" in names and "UserName" in names


def main():
    print()
    print("╭──────────────────────────────────────────╮")
    print("│          CSDN 登录助手 v1.0              │")
    print("╰──────────────────────────────────────────╯")
    print()
    print("📋 使用说明：")
    print("   1. 会打开一个独立的浏览器窗口（CSDN 登录页）")
    print("   2. 请在浏览器中完成 CSDN 登录（扫码或账号密码均可）")
    print("   3. 登录成功后系统会自动保存 Cookie")
    print("   4. 成功后即可在 GEO 发布系统中发布文章到 CSDN")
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

        print("[1/4] 正在打开 CSDN 登录页...")
        page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=60000)
        time.sleep(2)

        already_logged_in = _has_login_cookies(context)
        if already_logged_in:
            print("[2/4] 检测到已登录状态！")
        else:
            print("[2/4] 请在浏览器中登录你的 CSDN 账号...")
            print()
            print("   ⏳ 等待登录中（最多10分钟）...")

            start = time.time()
            last_report = -1
            while time.time() - start < 600:
                time.sleep(3)
                try:
                    current_url = page.url
                except Exception:
                    current_url = ""

                # 判定一：种下了 UserToken/UserName Cookie
                if _has_login_cookies(context):
                    already_logged_in = True
                    break
                # 判定二：URL 已离开登录页且回到 csdn.net 主站
                if (
                    "passport.csdn.net" not in current_url
                    and "csdn.net" in current_url
                    and "login" not in current_url.lower()
                ):
                    time.sleep(2)  # 等 Cookie 落盘
                    if _has_login_cookies(context):
                        already_logged_in = True
                        break

                elapsed = int(time.time() - start)
                if elapsed // 60 > last_report:
                    last_report = elapsed // 60
                    print(f"   ⏳ 已等待 {last_report} 分钟...")

        if not already_logged_in:
            print()
            print("❌ 登录超时或未检测到登录态，请重新运行此脚本")
            browser.close()
            return False

        print()
        print("   ✅ 检测到登录成功！")

        # 回到主站确保各域 Cookie 齐全
        try:
            page.goto(HOME_URL, wait_until="domcontentloaded", timeout=30000)
            time.sleep(2)
        except Exception:
            pass

        # 保存 Cookie
        print("[3/4] 正在保存 Cookie...")
        cookies = context.cookies()
        with open(COOKIES_FILE, "w", encoding="utf-8") as f:
            json.dump(cookies, f, ensure_ascii=False, indent=2)

        print(f"   ✅ 已保存 {len(cookies)} 个 Cookie")
        print(f"   📁 路径: {COOKIES_FILE}")

        # 显示解析到的用户名
        username = None
        for c in cookies:
            if c.get("name") == "UserName":
                username = c.get("value")
                break
        if username:
            from urllib.parse import unquote
            print(f"   👤 当前账号: {unquote(username)}")

        # 简单验证：Cookie 中包含登录态字段即视为有效
        print("[4/4] 正在验证 Cookie 有效性...")
        if _has_login_cookies(context):
            print("   ✅ Cookie 验证成功！")
            print()
            print("╭──────────────────────────────────────────╮")
            print("│  🎉 完成！现在可以在 GEO 发布系统发布到 CSDN │")
            print("╰──────────────────────────────────────────╯")
            success = True
        else:
            print("   ⚠️ 未检测到 UserToken/UserName Cookie，登录态可能不完整，建议重试")
            success = False

        time.sleep(2)
        browser.close()
        return success


if __name__ == "__main__":
    success = main()
    input("\n按回车键退出...")
    sys.exit(0 if success else 1)
