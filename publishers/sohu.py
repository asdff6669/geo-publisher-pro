from playwright.sync_api import sync_playwright
import json
import time
import re
from pathlib import Path
from typing import Dict, List, Optional
from config.settings import COOKIES_DIR, DATA_DIR, RECORDS_DIR

try:
    from core.account_manager import AccountManager
except ImportError:  # account_manager 由并行工程师实现，未就绪时回退旧默认路径
    AccountManager = None

UPLOADS_DIR = DATA_DIR / "uploads"

# ===== 搜狐号页面选择器（搜狐号改版时集中在此维护）=====
# !!! 注意：以下选择器均为「待首次登录后实测校准」的合理猜测 !!!
# 搜狐号后台 mp.sohu.com 编辑器 DOM 尚未实测，首次拿到登录态后需逐项核对。
# --- 猜测依据：常见富文本编辑器模式（input placeholder / contenteditable / 按钮文案）---
# 标题：常见为 placeholder 含“标题”的 input；也可能是 contenteditable 标题块
SEL_TITLE_INPUT = 'input[placeholder*="标题"], [contenteditable="true"][data-placeholder*="标题"], [class*="title"] input'
# 正文：常见富文本编辑区为 contenteditable=true 的 div（搜狐号历史上用自研编辑器/UEditor 变体，若实测为 iframe 需改为 frame_locator）
SEL_EDITOR_BODY = '[contenteditable="true"]'
# 发布按钮
SEL_PUBLISH_BUTTON = 'button:has-text("发布"), [class*="publish"] button:has-text("发布")'
# 存草稿按钮
SEL_DRAFT_BUTTON = 'button:has-text("存草稿"), button:has-text("保存草稿")'
# 标签输入框（搜狐号图文发布通常在发布弹窗/侧栏中设置标签，实测后校准）
SEL_TAG_INPUT = 'input[placeholder*="标签"], input[placeholder*="关键词"]'
# 图片上传
SEL_FILE_INPUT = 'input[type="file"]'
SEL_IMAGE_BUTTON = 'button[title*="图片"], [class*="toolbar"] button:has-text("图片"), [class*="insert-image"]'
SEL_CONFIRM_BUTTON = 'button:has-text("确认"), button:has-text("确定"), button:has-text("插入")'
# 发布成功信号：全页面轮询成功关键词（发布成功/提交成功/审核）
SEL_SUCCESS_TOAST = 'text=发布成功, text=提交成功, text=审核, [class*="success"]'
# 登录态判定：搜狐通行证登录页特征
SEL_LOGIN_INPUTS = 'input[placeholder*="手机"], input[placeholder*="邮箱"], input[placeholder*="密码"], input[type="password"]'
SEL_LOGIN_CONTAINER = '[class*="login"], [class*="passport"], [id*="login"]'


def parse_markdown_images(content: str) -> List[Dict]:
    pattern = r'!\[([^\]]*)\]\(([^)]+)\)'
    matches = re.findall(pattern, content)
    result = []
    for i, (alt, url) in enumerate(matches):
        result.append({"index": i, "alt": alt, "url": url, "placeholder": url})
    return result


def resolve_image_path(image_url: str) -> Optional[str]:
    if image_url.startswith("/uploads/"):
        rel = image_url[len("/uploads/"):]
        local = UPLOADS_DIR / rel
        if local.exists():
            return str(local)
    if image_url.startswith(("http://", "https://")):
        return None  # 搜狐号发布器暂不支持远程图下载，仅本地路径
    p = Path(image_url)
    if p.exists():
        return str(p)
    return None


class SohuPublisher:
    """搜狐号发布器（mp.sohu.com）。

    ⚠️ 当前为骨架实现：编辑器选择器未经实测，首次拿到登录态后需校准文件顶部 SEL_* 常量。
    """

    def __init__(self, headless: bool = True, client_id=None):
        # client_id 为 None 时 AccountManager 自动回退旧格式 data/cookies/sohu.json
        if AccountManager is not None:
            self.cookies_file = AccountManager().get_cookies_path(client_id, 'sohu')
        else:
            self.cookies_file = COOKIES_DIR / "sohu.json"
        self.client_id = client_id
        # 搜狐号图文发布页；若打不开会退回首页找发布入口
        self.publish_url = "https://mp.sohu.com/mpfe/v4/main/news/article"
        self.home_url = "https://mp.sohu.com/"
        self.headless = headless
        self.user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        self.browser_args = [
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox",
            "--disable-setuid-sandbox",
            "--disable-dev-shm-usage",
        ]
        self.anti_detect_script = """
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            window.chrome = { runtime: {} };
            Object.defineProperty(navigator, 'languages', { get: () => ['zh-CN', 'zh', 'en'] });
            Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
        """

    def publish(self, title: str, content: str, tags: List[str], images: List[str] = None, auto_publish: bool = True) -> Dict:
        """发布图文到搜狐号。

        返回 dict 约定（与 baijiahao 一致）：
            status: published / draft / failed / login_required / not_configured
            message: 中文友好提示；url: 当前页面地址；time: %Y-%m-%d %H:%M:%S
        """
        if not self.cookies_file.exists():
            return {
                'status': 'not_configured',
                'message': '未找到搜狐号登录态（data/cookies/sohu.json）。请先运行 login_sohu.py 完成登录。',
                'url': '',
                'time': time.strftime('%Y-%m-%d %H:%M:%S'),
            }

        image_map = self._build_image_map(content)
        if images:
            for img in images:
                local = resolve_image_path(img)
                if local:
                    image_map[img] = local

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=self.headless, args=self.browser_args)
            context = browser.new_context(
                viewport={'width': 1920, 'height': 1080},
                locale="zh-CN",
                timezone_id="Asia/Shanghai",
                user_agent=self.user_agent,
            )
            context.add_init_script(self.anti_detect_script)

            expired_count = self._load_cookies(context)
            page = context.new_page()

            # 打开图文发布页；打不开则退回首页尝试找发布入口
            self._goto_editor(page)

            cookie_hint = f"（检测到 {expired_count} 条 Cookie 已过期，登录态可能失效）" if expired_count else ""
            if self._check_login_required(page):
                if self.headless:
                    browser.close()
                    return {
                        'status': 'login_required',
                        'message': f'搜狐号Cookies已过期{cookie_hint}，需要重新登录。请运行 login_sohu.py 或以 headless=False 模式启动手动登录。',
                        'url': page.url,
                        'time': time.strftime('%Y-%m-%d %H:%M:%S'),
                    }
                print("需要登录搜狐号")
                self._manual_login(page, context)
                self._goto_editor(page)
                if self._check_login_required(page):
                    browser.close()
                    return {
                        'status': 'login_required',
                        'message': '登录后仍无法进入搜狐号编辑页面，请检查账号状态。',
                        'url': page.url,
                        'time': time.strftime('%Y-%m-%d %H:%M:%S'),
                    }

            # 等待编辑器就绪（轮询真实尺寸，最多 120s；失败后刷新重试一次）
            if not self._wait_editor_ready(page, timeout=120):
                print("编辑区首次渲染超时（120s），刷新页面重试...")
                try:
                    page.reload(timeout=60000, wait_until='domcontentloaded')
                except Exception:
                    pass
                if not self._wait_editor_ready(page, timeout=120):
                    shot = self._save_debug_screenshot(page, title)
                    cur_url, pg_title = self._page_info(page)
                    browser.close()
                    return {
                        'status': 'failed',
                        'message': f'搜狐号编辑页面加载失败，编辑区未渲染完成（选择器可能需校准）。当前页面: {pg_title} ({cur_url})',
                        'url': cur_url,
                        'time': time.strftime('%Y-%m-%d %H:%M:%S'),
                        'screenshot': shot or '',
                    }

            print("填写标题...")
            self._fill_title(page, title)

            print("填写正文...")
            self._fill_content_with_images(page, content, image_map)

            print("添加标签...")
            self._add_tags(page, tags[:5])

            if auto_publish:
                print("自动发布中...")
                result = self._do_publish(page, title)
            else:
                print("auto_publish=False，仅保存草稿...")
                result = self._save_draft(page, title)

            # 回写 cookies
            self._save_cookies(context)
            browser.close()
            return result

    # ---------- cookies ----------

    def _load_cookies(self, context) -> int:
        """加载 data/cookies/sohu.json（playwright cookie 格式），剔除过期项，返回过期条数。"""
        expired_count = 0
        with open(self.cookies_file, 'r', encoding='utf-8') as f:
            cookies = json.load(f)
        now_ts = time.time()
        valid_cookies = []
        for c in cookies:
            if not c.get("name") or not c.get("value") or c["value"] == "undefined":
                continue
            expires = c.get("expires", -1)
            if expires and expires > 0 and expires < now_ts:
                expired_count += 1
                continue
            valid_cookies.append(c)
        if valid_cookies:
            context.add_cookies(valid_cookies)
        if expired_count:
            print(f"警告: {expired_count} 条已过期的搜狐号 Cookie 已被剔除，登录态可能失效，建议重新登录。")
        return expired_count

    def _save_cookies(self, context):
        try:
            cookies = context.cookies()
            self.cookies_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.cookies_file, 'w', encoding='utf-8') as f:
                json.dump(cookies, f)
        except Exception as e:
            print(f"搜狐号 Cookies 回写失败: {e}")

    # ---------- 页面导航 ----------

    def _goto_editor(self, page):
        """打开图文发布页；若发布页打不开，退回首页尝试点击发布入口。"""
        try:
            page.goto(self.publish_url, timeout=60000, wait_until='domcontentloaded')
        except Exception as e:
            print(f"goto 搜狐号编辑页未完全加载（{e}），继续尝试显式等待...")
        try:
            page.wait_for_load_state('networkidle', timeout=30000)
        except Exception:
            print("networkidle 等待超时，继续以显式等待方式加载编辑器...")
        time.sleep(5)

        # 发布页疑似打不开（404/跳回首页）时，从首页找发布入口
        if self._check_login_required(page):
            return
        if page.locator(SEL_TITLE_INPUT).count() == 0 and 'article' not in page.url:
            print("发布页未直达，尝试从搜狐号首页进入发布入口...")
            try:
                page.goto(self.home_url, timeout=60000, wait_until='domcontentloaded')
                time.sleep(3)
                # 待实测校准：搜狐号后台首页的「发布文章/写文章」入口文案
                entry = page.locator('text=发布文章, text=写文章, text=发布图文, a:has-text("发布")').first
                if entry.count() > 0 and entry.is_visible():
                    entry.click()
                    time.sleep(5)
            except Exception as e:
                print(f"从首页进入发布入口失败: {e}")

    # ---------- 编辑器就绪 ----------

    def _wait_editor_ready(self, page, timeout: int = 120) -> bool:
        """轮询等待编辑器真正渲染完成（标题容器有实际尺寸），最多 120s。

        SPA 编辑器 DOM attached 时元素可能是 0x0，不能用 visible/attached 判定，
        必须轮询真实尺寸。期间顺手关闭可能出现的新手引导弹窗。
        注意：SEL_TITLE_INPUT 为待校准选择器，实测后同步修改本函数内的 JS 查询。
        """
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                know = page.locator('button:has-text("我知道了"), button:has-text("知道了"), [class*="close"]:visible')
                if know.count() > 0 and know.first.is_visible():
                    know.first.click(force=True)
            except Exception:
                pass
            try:
                ready = page.evaluate("""() => {
                    const el = document.querySelector('input[placeholder*="标题"]')
                        || document.querySelector('[contenteditable="true"][data-placeholder*="标题"]')
                        || document.querySelector('[class*="title"] input');
                    if (!el) return false;
                    const r = el.getBoundingClientRect();
                    if (r.width < 100 || r.height < 10) return false;
                    return !!document.querySelector('[contenteditable="true"]');
                }""")
                if ready:
                    return True
            except Exception:
                pass
            time.sleep(2)
        return False

    # ---------- 填写 ----------

    def _fill_title(self, page, title: str):
        """填写标题：优先 input.fill，contenteditable 则用 click + keyboard。"""
        try:
            inp = page.locator('input[placeholder*="标题"]').first
            if inp.count() > 0:
                inp.click(timeout=10000)
                inp.fill(title[:64])
                time.sleep(0.5)
                return
        except Exception as e:
            print(f"input 方式填标题失败，尝试 contenteditable: {e}")
        try:
            title_el = page.locator(SEL_TITLE_INPUT).first
            title_el.click(force=True, timeout=10000)
            time.sleep(0.3)
            page.keyboard.press('Control+A')
            page.keyboard.press('Delete')
            page.keyboard.insert_text(title[:64])
            time.sleep(0.8)
        except Exception as e:
            print(f"填写标题异常: {e}")

    def _fill_content_with_images(self, page, content: str, image_map: Dict[str, str]):
        """填写正文：click 聚焦后 keyboard.insert_text 分段输入；遇 markdown 图片占位符尝试本地上传。"""
        editor = page.locator(SEL_EDITOR_BODY).last  # 标题也可能是 contenteditable，正文取最后一个
        try:
            editor.click(force=True, timeout=10000)
        except Exception as e:
            print(f"正文编辑区点击失败（选择器可能需校准）: {e}")
            return
        time.sleep(0.3)

        parts = re.split(r'(!\[[^\]]*\]\([^)]+\))', content)
        for part in parts:
            part = part.strip()
            if not part:
                continue
            img_match = re.match(r'!\[([^\]]*)\]\(([^)]+)\)', part)
            if img_match:
                url = img_match.group(2)
                if url in image_map:
                    self._insert_image_inline(page, image_map[url])
                    try:
                        editor.click()
                    except Exception:
                        pass
                time.sleep(0.5)
                continue
            # 按空行分段，逐段 insert_text，段间回车
            for para in part.split('\n\n'):
                para = para.strip()
                if not para:
                    continue
                try:
                    page.keyboard.insert_text(para)
                    page.keyboard.press('Enter')
                except Exception as e:
                    print(f"正文段落输入异常: {e}")
                time.sleep(0.3)

    def _insert_image_inline(self, page, image_path: str):
        """正文插图：优先工具栏图片按钮 → file input；失败则直接扫描所有 file input 兜底。"""
        try:
            img_btn = page.locator(SEL_IMAGE_BUTTON).first
            if img_btn.count() > 0 and img_btn.is_visible():
                img_btn.click()
                try:
                    page.wait_for_selector(SEL_FILE_INPUT, state='attached', timeout=5000)
                except Exception:
                    pass
            file_input = page.locator(SEL_FILE_INPUT).first
            if file_input.count() > 0:
                file_input.set_input_files(image_path)
                try:
                    page.wait_for_load_state('networkidle', timeout=15000)
                except Exception:
                    pass
                confirm_btn = page.locator(SEL_CONFIRM_BUTTON).first
                if confirm_btn.count() > 0 and confirm_btn.is_visible():
                    confirm_btn.click()
                    time.sleep(1)
                print(f"图片上传成功: {image_path}")
                return
        except Exception as e:
            print(f"图片按钮上传失败: {e}，尝试直接扫描 file input")
        # 兜底：遍历所有 file input
        try:
            file_inputs = page.locator(SEL_FILE_INPUT)
            for i in range(file_inputs.count()):
                try:
                    file_inputs.nth(i).set_input_files(image_path)
                    return
                except Exception:
                    continue
            print("所有文件输入框均不可用，跳过该图片")
        except Exception as e:
            print(f"图片上传兜底也失败: {e}")

    def _add_tags(self, page, tags: List[str]):
        """添加标签；找不到输入框则容错跳过（搜狐号标签可能在发布弹窗内，待实测校准）。"""
        if not tags:
            return
        tag_input = page.locator(SEL_TAG_INPUT)
        if tag_input.count() == 0:
            print("未找到标签输入框，跳过标签添加。")
            return
        tag_input = tag_input.first
        for tag in tags:
            try:
                tag_input.fill(tag)
                page.keyboard.press('Enter')
                time.sleep(0.5)
            except Exception as e:
                print(f"标签 '{tag}' 添加失败: {e}")

    # ---------- 发布 / 草稿 ----------

    def _do_publish(self, page, title: str) -> Dict:
        """点击发布：全页面轮询成功关键词（发布成功/提交成功/审核）+ URL 跳转兜底。"""
        result = {
            'platform': 'sohu',
            'title': title,
            'status': 'failed',
            'url': page.url,
            'time': time.strftime('%Y-%m-%d %H:%M:%S'),
        }
        try:
            publish_btn = page.locator(SEL_PUBLISH_BUTTON).first
            publish_btn.wait_for(state='visible', timeout=5000)
            before_url = page.url
            publish_btn.click()
            time.sleep(2)

            # 可能的发布确认弹窗（待实测校准）
            try:
                dialog_confirm = page.locator(
                    '[class*="modal"] button:has-text("确认"), [class*="modal"] button:has-text("确定"), '
                    '[class*="dialog"] button:has-text("发布"), [class*="modal"] button:has-text("发布")'
                )
                if dialog_confirm.count() > 0 and dialog_confirm.first.is_visible():
                    dialog_confirm.first.click()
                    time.sleep(2)
            except Exception as e:
                print(f"发布确认弹窗处理跳过: {e}")

            # 轮询成功信号：页面全文关键词 或 跳转离开编辑页
            success_keywords = ('发布成功', '提交成功', '审核')
            deadline = time.time() + 25
            while time.time() < deadline:
                try:
                    body_text = page.locator('body').inner_text()
                    if any(k in body_text for k in success_keywords):
                        result['status'] = 'published'
                        result['url'] = page.url
                        result['message'] = '发布成功（检测到发布成功/提交成功/审核提示）。'
                        return result
                except Exception:
                    pass
                try:
                    cur = page.url
                    if cur != before_url and 'article' not in cur:
                        result['status'] = 'published'
                        result['url'] = cur
                        result['message'] = '发布成功（页面已跳转）。'
                        return result
                except Exception:
                    pass
                time.sleep(1)

            if self._try_save_draft(page):
                result['status'] = 'draft'
                result['url'] = page.url
                result['message'] = '未检测到发布成功信号，内容已尝试保存为草稿，请人工确认。'
                return result
            result['message'] = '发布结果未知：未检测到成功提示或页面跳转，草稿保存也失败。'
        except Exception as e:
            print(f"发布按钮操作失败: {e}，尝试保存草稿...")
            if self._try_save_draft(page):
                result['status'] = 'draft'
                result['url'] = page.url
                result['message'] = f'发布按钮操作失败: {str(e)}，内容已保存为草稿。'
                return result
            result['message'] = f'发布失败: {str(e)}'

        cur_url, pg_title = self._page_info(page)
        result['url'] = cur_url
        result['message'] += f' 当前页面: {pg_title} ({cur_url})'
        shot = self._save_debug_screenshot(page, title)
        if shot:
            result['screenshot'] = shot
        return result

    def _save_draft(self, page, title: str) -> Dict:
        """auto_publish=False 时仅保存草稿，不点击发布。"""
        result = {
            'platform': 'sohu',
            'title': title,
            'status': 'failed',
            'url': page.url,
            'time': time.strftime('%Y-%m-%d %H:%M:%S'),
        }
        if self._try_save_draft(page):
            result['status'] = 'draft'
            result['url'] = page.url
            result['message'] = 'auto_publish=False，内容已保存为草稿。'
        else:
            cur_url, pg_title = self._page_info(page)
            result['url'] = cur_url
            result['message'] = f'草稿保存失败：未找到可用的草稿按钮。当前页面: {pg_title} ({cur_url})'
            shot = self._save_debug_screenshot(page, title)
            if shot:
                result['screenshot'] = shot
        return result

    def _try_save_draft(self, page) -> bool:
        try:
            draft_btn = page.locator(SEL_DRAFT_BUTTON).first
            if draft_btn.count() > 0:
                draft_btn.click()
                try:
                    page.wait_for_load_state('networkidle', timeout=10000)
                except Exception:
                    pass
                return True
        except Exception as e:
            print(f"保存草稿失败: {e}")
        return False

    # ---------- 登录 ----------

    def _check_login_required(self, page) -> bool:
        current_url = page.url
        if "login" in current_url or "passport" in current_url or "register" in current_url:
            return True
        try:
            if page.locator(SEL_LOGIN_INPUTS).count() > 0 and page.locator(SEL_TITLE_INPUT).count() == 0:
                return True
        except Exception:
            pass
        return False

    def _manual_login(self, page, context):
        print("请在浏览器中完成搜狐号登录...")
        print("登录后按回车继续...")
        input()
        self._save_cookies(context)
        print("Cookies已保存")

    # ---------- 工具 ----------

    def _build_image_map(self, content: str) -> Dict[str, str]:
        parsed = parse_markdown_images(content)
        image_map = {}
        for img in parsed:
            placeholder = img['placeholder']
            local = resolve_image_path(placeholder)
            if local:
                image_map[placeholder] = local
        return image_map

    def _page_info(self, page):
        try:
            return page.url, page.title()
        except Exception:
            return getattr(page, 'url', ''), ''

    def _save_debug_screenshot(self, page, title: str) -> Optional[str]:
        try:
            RECORDS_DIR.mkdir(parents=True, exist_ok=True)
            safe_title = re.sub(r'[\\/:*?"<>|]', '_', title)[:20]
            shot_path = RECORDS_DIR / f"sohu_fail_{safe_title}_{int(time.time())}.png"
            page.screenshot(path=str(shot_path), full_page=True)
            print(f"已保存排查截图: {shot_path}")
            return str(shot_path)
        except Exception as e:
            print(f"截图保存失败: {e}")
            return None
