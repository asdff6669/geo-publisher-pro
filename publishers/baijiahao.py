from playwright.sync_api import sync_playwright
import json
import time
import re
import io
import os
import requests as http_requests
from pathlib import Path
from typing import Dict, List, Optional
from config.settings import COOKIES_DIR, DATA_DIR, RECORDS_DIR

try:
    from core.account_manager import AccountManager
except ImportError:  # account_manager 由并行工程师实现，未就绪时回退旧默认路径
    AccountManager = None

UPLOADS_DIR = DATA_DIR / "uploads"

# ===== 百家号页面选择器（百家号改版时集中在此维护）=====
# --- 2025 新版编辑器（/builder/rc/edit?type=news）实测确认 ---
# 标题：Lexical 富文本框（contenteditable div），外层 .input-box 带 data-testid="news-title-input"
SEL_TITLE_INPUT = '.input-box[data-testid="news-title-input"] [contenteditable="true"]'
# 正文：新版编辑器为 contenteditable div（class 含 FeEditorApp-），不再是 iframe
SEL_EDITOR_IFRAME = None
SEL_EDITOR_DIV = 'div[class*="FeEditorApp-"][contenteditable="true"]'
SEL_EDITOR_BODY = 'body'
SEL_PUBLISH_BUTTON = 'button.cheetah-btn-primary:has-text("发布")'
SEL_DRAFT_BUTTON = 'button:has-text("存草稿")'
SEL_TAG_INPUT = 'input[placeholder*="标签"]'  # 新版编辑页暂未发现标签输入框，_add_tags 已做容错跳过
SEL_FILE_INPUT = 'input[type="file"]'
SEL_CONFIRM_BUTTON = 'button:has-text("确认"), button:has-text("确定"), button:has-text("插入")'
SEL_IMAGE_BUTTON = '.edui-editor .edui-for-insertimage, [data-function="图片"], .editor-toolbar button[title*="图片"], button:has-text("图片")'
SEL_IMAGE_CAPTION = '.img-caption input, input[placeholder*="图片说明"], input[placeholder*="说明"]'
SEL_COVER_ENTRY = 'text=设置封面, text=添加封面, .cover-setting, [class*="cover"]'
SEL_COVER_UPLOAD = 'text=上传封面, text=本地上传'
# 发布成功信号：成功提示 toast（百家号发布成功通常出现“发布成功/提交成功/审核”字样）
SEL_SUCCESS_TOAST = 'text=发布成功, text=提交成功, text=审核, .publish-success, [class*="success"]'
# 登录态判定
SEL_LOGIN_INPUTS = 'input[placeholder*="手机"], input[placeholder*="密码"]'
SEL_LOGIN_CONTAINER = '.login-container, .passport-container, .login-body'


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
        return image_url
    p = Path(image_url)
    if p.exists():
        return str(p)
    return None


def download_and_compress_image(source: str, max_size_mb: float = 2.0) -> Optional[str]:
    from PIL import Image
    tmp_dir = DATA_DIR / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    timestamp = str(int(time.time() * 1000))
    local_path = None

    if source.startswith(("http://", "https://")):
        try:
            resp = http_requests.get(source, timeout=30, stream=True)
            if resp.status_code != 200:
                return None
            ext = source.rsplit('.', 1)[-1][:4] if '.' in source.split('/')[-1] else 'jpg'
            tmp_file = tmp_dir / f"download_{timestamp}.{ext}"
            with open(str(tmp_file), 'wb') as f:
                for chunk in resp.iter_content(8192):
                    f.write(chunk)
            local_path = str(tmp_file)
        except Exception as e:
            print(f"Download failed: {source} -> {e}")
            return None
    else:
        local_path = source

    if not local_path or not Path(local_path).exists():
        return None

    file_size = Path(local_path).stat().st_size
    if file_size <= max_size_mb * 1024 * 1024:
        return local_path

    try:
        img = Image.open(local_path)
        if img.width > 1280 or img.height > 720:
            img.thumbnail((1280, 720), Image.LANCZOS)
        compressed_path = str(tmp_dir / f"compressed_{timestamp}.jpg")
        img = img.convert("RGB")
        img.save(compressed_path, format="JPEG", quality=85)
        return compressed_path
    except Exception as e:
        print(f"Compress failed: {local_path} -> {e}")
        return local_path


class BaijiahaoPublisher:
    def __init__(self, headless: bool = True, client_id=None):
        # client_id 为 None 时 AccountManager 自动回退旧格式 data/cookies/baijiahao.json
        if AccountManager is not None:
            self.cookies_file = AccountManager().get_cookies_path(client_id, 'baijiahao')
        else:
            self.cookies_file = COOKIES_DIR / "baijiahao.json"
        self.client_id = client_id
        self.publish_url = "https://baijiahao.baidu.com/builder/rc/edit?type=news"
        self.login_url = "https://baijiahao.baidu.com/"
        self.headless = headless
        self.user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        self.browser_args = [
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox",
            "--disable-setuid-sandbox",
            "--disable-dev-shm-usage",
            "--disable-web-security",
            "--disable-features=IsolateOrigins,site-per-process",
        ]
        self.anti_detect_script = """
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            window.chrome = { runtime: {} };
            Object.defineProperty(navigator, 'languages', { get: () => ['zh-CN', 'zh', 'en'] });
            Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
        """

    def publish(self, title: str, content: str, tags: List[str], images: List[str] = None, auto_publish: bool = True) -> Dict:
        image_map = self._build_image_map(content)

        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=self.headless,
                args=self.browser_args
            )
            context = browser.new_context(
                viewport={'width': 1920, 'height': 1080},
                locale="zh-CN",
                timezone_id="Asia/Shanghai",
                user_agent=self.user_agent
            )
            context.add_init_script(self.anti_detect_script)

            expired_count = 0
            if self.cookies_file.exists():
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
                        print(f"警告: {expired_count} 条已过期的百家号 Cookie 已被剔除，登录态可能失效，建议重新登录。")

            page = context.new_page()
            # 记录加载失败的资源请求（编辑器 SPA 慢渲染/卡死时便于定位是哪个 CDN 被拦）
            failed_requests = []
            page.on('requestfailed', lambda req: failed_requests.append(f"{req.url[:100]} ({req.failure})"))
            # 新版编辑器加载较慢：放宽 goto 超时、仅等 DOM 就绪，后续靠显式等待把关
            try:
                page.goto(self.publish_url, timeout=60000, wait_until='domcontentloaded')
            except Exception as e:
                print(f"goto 编辑页未完全加载（{e}），继续尝试显式等待编辑器...")
            # 新版编辑器为重型 SPA，networkidle 可能长时间不达成；超时不视为失败
            try:
                page.wait_for_load_state('networkidle', timeout=30000)
            except Exception:
                print("networkidle 等待超时，继续以显式等待方式加载编辑器...")
            time.sleep(5)

            cookie_hint = f"（检测到 {expired_count} 条 Cookie 已过期，登录态可能失效）" if expired_count else ""
            needs_login = self._check_login_required(page)
            if needs_login:
                if self.headless:
                    browser.close()
                    return {'status': 'login_required', 'message': f'百家号Cookies已过期{cookie_hint}，需要重新登录。请运行 login_baijiahao.py 或以 headless=False 模式启动手动登录。'}
                print("需要登录百家号")
                self._manual_login(page, context)
                try:
                    page.goto(self.publish_url, timeout=60000, wait_until='domcontentloaded')
                except Exception:
                    pass
                try:
                    page.wait_for_load_state('networkidle', timeout=30000)
                except Exception:
                    pass
                time.sleep(5)
                if self._check_login_required(page):
                    browser.close()
                    return {'status': 'login_required', 'message': '登录后仍无法进入编辑页面，请检查账号状态。'}

            title_input = page.locator(SEL_TITLE_INPUT).first
            # 注意：新版编辑器是重型 SPA，headless 下编辑区平均要 40 秒才真正渲染出尺寸；
            # DOM attached 时元素是 0x0，等 visible/attached 都会误判，必须轮询真实尺寸
            if not self._wait_editor_ready(page, timeout=120):
                print("编辑区首次渲染超时（120s），刷新页面重试...")
                try:
                    page.reload(timeout=60000, wait_until='domcontentloaded')
                    page.wait_for_load_state('networkidle', timeout=30000)
                except Exception:
                    pass
                if not self._wait_editor_ready(page, timeout=120):
                    shot = self._save_debug_screenshot(page, title)
                    cur_url = page.url
                    pg_title = ''
                    try:
                        pg_title = page.title()
                    except Exception:
                        pass
                    if failed_requests:
                        print(f"加载失败的资源请求（{len(failed_requests)} 条）:")
                        for fr in failed_requests[:10]:
                            print("  ", fr)
                    browser.close()
                    return {'status': 'failed', 'message': f'编辑页面加载失败，编辑区未渲染完成。当前页面: {pg_title} ({cur_url})', 'screenshot': shot or ''}

            print("填写标题...")
            # 渲染完成后标题框有真实尺寸，点击聚焦输入（上限 64 字）
            try:
                title_input.click(force=True, timeout=10000)
            except Exception:
                page.evaluate("""() => {
                    const el = document.querySelector('.input-box[data-testid="news-title-input"] [contenteditable="true"]');
                    if (el) el.focus();
                }""")
            time.sleep(0.3)
            page.keyboard.press('Control+A')
            page.keyboard.press('Delete')
            page.keyboard.insert_text(title[:64])
            time.sleep(0.8)
            # 验证标题真的填进去了；键盘输入无效时用 execCommand 兜底（Lexical 支持）
            try:
                if not title_input.inner_text().strip():
                    print("键盘输入未生效，改用 JS execCommand 填入标题...")
                    page.evaluate("""(txt) => {
                        const el = document.querySelector('.input-box[data-testid="news-title-input"] [contenteditable="true"]');
                        if (el) { el.focus(); document.execCommand('selectAll', false, null); document.execCommand('insertText', false, txt); }
                    }""", title[:64])
                    time.sleep(0.5)
            except Exception as e:
                print(f"标题验证/兜底异常: {e}")

            print("填写正文（含图片上传）...")
            self._fill_content_with_images(page, content, image_map)

            print("添加标签...")
            self._add_tags(page, tags[:5])

            if image_map:
                first_img = list(image_map.values())[0]
                if first_img:
                    print("设置封面图...")
                    self._upload_cover_image(page, first_img)

            if auto_publish:
                print("自动发布中...")
                result = self._do_publish(page, title)
            else:
                print("auto_publish=False，仅保存草稿...")
                result = self._save_draft(page, title)

            cookies = context.cookies()
            self.cookies_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.cookies_file, 'w', encoding='utf-8') as f:
                json.dump(cookies, f)

            browser.close()
            return result

    def _wait_editor_ready(self, page, timeout: int = 90) -> bool:
        """轮询等待新版编辑器真正渲染完成（标题容器有实际尺寸，且正文编辑 div 就位）。

        新版编辑器为重型 SPA，headless 下编辑区平均需 40 秒渲染；DOM attached 时
        元素尺寸为 0x0，不能用 visible/attached 判定。期间顺手关闭功能介绍弹窗。
        """
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                know = page.locator('button:has-text("我知道了")')
                if know.count() > 0 and know.first.is_visible():
                    know.first.click(force=True)
            except Exception:
                pass
            try:
                ready = page.evaluate("""() => {
                    const b = document.querySelector('.input-box[data-testid="news-title-input"]');
                    if (!b) return false;
                    const r = b.getBoundingClientRect();
                    if (r.width < 100 || r.height < 10) return false;
                    const ed = document.querySelector('div[class*="FeEditorApp-"][contenteditable="true"]');
                    return !!ed;
                }""")
                if ready:
                    return True
            except Exception:
                pass
            time.sleep(2)
        return False

    def _do_publish(self, page, title: str) -> Dict:
        """点击发布并用显式等待验证结果：成功提示 toast 或跳转离开编辑页。"""
        result = {
            'platform': 'baijiahao',
            'title': title,
            'status': 'failed',
            'url': page.url,
            'time': time.strftime('%Y-%m-%d %H:%M:%S')
        }
        try:
            publish_btn = page.locator(SEL_PUBLISH_BUTTON).first
            publish_btn.wait_for(state='visible', timeout=5000)
            before_url = page.url
            publish_btn.click()
            time.sleep(2)

            # 新版编辑器点击“发布”后可能弹出发布确认/声明弹窗，尝试点击其中最终的确认/发布按钮
            # （弹窗按钮在 DOM 中位于页头按钮之后，故排除 .first 的页头按钮）
            try:
                dialog_confirm = page.locator(
                    '.cheetah-modal button:has-text("确认"), .cheetah-modal button:has-text("确定"), '
                    '.cheetah-modal button:has-text("发布"), .cheetah-dialog button:has-text("发布"), '
                    '[class*="modal"] button.cheetah-btn-primary, [class*="dialog"] button.cheetah-btn-primary'
                )
                if dialog_confirm.count() > 0 and dialog_confirm.first.is_visible():
                    dialog_confirm.first.click()
                    time.sleep(2)
            except Exception as e:
                print(f"发布确认弹窗处理跳过: {e}")

            # 等待成功信号：轮询页面全文找成功关键词（toast/弹窗/遮罩任何形式都算）
            # 百家号成功文案实测为「提交成功，正在审核中」「发布成功」等
            success_keywords = ('提交成功', '发布成功', '审核中', '发布完成')
            deadline = time.time() + 25
            while time.time() < deadline:
                try:
                    body_text = page.locator('body').inner_text()
                    if any(k in body_text for k in success_keywords):
                        result['status'] = 'published'
                        result['url'] = page.url
                        result['message'] = '发布成功（检测到提交成功/审核中提示）。'
                        return result
                except Exception:
                    pass
                # 页面已跳转离开编辑页也算成功
                try:
                    cur = page.url
                    if cur != before_url and 'edit' not in cur:
                        result['status'] = 'published'
                        result['url'] = cur
                        result['message'] = '发布成功（页面已跳转）。'
                        return result
                except Exception:
                    pass
                time.sleep(1)

            # 未检测到成功信号：尝试保存草稿兜底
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

        result['url'] = page.url
        shot = self._save_debug_screenshot(page, title)
        if shot:
            result['screenshot'] = shot
        return result

    def _save_draft(self, page, title: str) -> Dict:
        """auto_publish=False 时仅保存草稿，不点击发布。"""
        result = {
            'platform': 'baijiahao',
            'title': title,
            'status': 'failed',
            'url': page.url,
            'time': time.strftime('%Y-%m-%d %H:%M:%S')
        }
        if self._try_save_draft(page):
            result['status'] = 'draft'
            result['url'] = page.url
            result['message'] = 'auto_publish=False，内容已保存为草稿。'
        else:
            result['message'] = '草稿保存失败：未找到可用的草稿按钮。'
            shot = self._save_debug_screenshot(page, title)
            if shot:
                result['screenshot'] = shot
        return result

    def _try_save_draft(self, page) -> bool:
        try:
            draft_btn = page.locator(SEL_DRAFT_BUTTON).first
            if draft_btn.count() > 0:
                draft_btn.click()
                page.wait_for_load_state('networkidle', timeout=10000)
                return True
        except Exception as e:
            print(f"保存草稿失败: {e}")
        return False

    def _save_debug_screenshot(self, page, title: str) -> Optional[str]:
        try:
            RECORDS_DIR.mkdir(parents=True, exist_ok=True)
            safe_title = re.sub(r'[\\/:*?"<>|]', '_', title)[:20]
            shot_path = RECORDS_DIR / f"baijiahao_fail_{safe_title}_{int(time.time())}.png"
            page.screenshot(path=str(shot_path), full_page=True)
            print(f"已保存排查截图: {shot_path}")
            return str(shot_path)
        except Exception as e:
            print(f"截图保存失败: {e}")
            return None

    def _build_image_map(self, content: str) -> Dict[str, str]:
        parsed = parse_markdown_images(content)
        image_map = {}
        for img in parsed:
            placeholder = img['placeholder']
            local = resolve_image_path(placeholder)
            if local:
                compressed = download_and_compress_image(local)
                if compressed:
                    image_map[placeholder] = compressed
                else:
                    image_map[placeholder] = local
        return image_map

    def _fill_content_with_images(self, page, content: str, image_map: Dict[str, str]):
        # 新版编辑器为 contenteditable div（class 含 FeEditorApp-），不再是 iframe
        editor = page.locator(SEL_EDITOR_DIV).first
        ce_ready = False
        for _ in range(30):
            try:
                if page.locator(SEL_EDITOR_DIV).count() > 0:
                    ce_attr = page.locator(SEL_EDITOR_DIV).first.get_attribute('contenteditable')
                    if ce_attr == 'true':
                        ce_ready = True
                        break
            except Exception:
                pass
            time.sleep(1.5)
        if not ce_ready:
            print("警告：正文编辑区 contenteditable 未就绪，仍尝试直接点击")
        try:
            editor.wait_for(state='attached', timeout=20000)
        except Exception:
            pass
        try:
            editor.click(force=True, timeout=5000)
        except Exception:
            pass
        time.sleep(0.3)

        # 使用 JS 直接插入内容（React 编辑器对模拟键盘不敏感时更可靠）
        self._insert_content_via_js(page, content, image_map)

    def _insert_content_via_js(self, page, content: str, image_map: Dict[str, str]):
        """通过 JS execCommand 插入内容，兼容 React 富文本编辑器"""
        # 将 markdown 转为纯文本段落
        parts = re.split(r'(!\[[^\]]*\]\([^)]+\))', content)
        for part in parts:
            part = part.strip()
            if not part:
                continue
            img_match = re.match(r'!\[([^\]]*)\]\(([^)]+)\)', part)
            if img_match:
                alt_text = img_match.group(1)
                url = img_match.group(2)
                if url in image_map:
                    self._insert_image_inline(page, image_map[url], alt_text)
                    editor = page.locator(SEL_EDITOR_DIV).first
                    editor.click()
                else:
                    page.evaluate("""(txt) => {
                        const ed = document.querySelector('div[class*="FeEditorApp-"][contenteditable="true"]');
                        if (ed) { ed.focus(); document.execCommand('insertText', false, txt); }
                    }""", alt_text)
                time.sleep(0.5)
            else:
                paragraphs = part.split('\n\n')
                for para in paragraphs:
                    para = para.strip()
                    if not para:
                        continue
                    # 去除 markdown 标记
                    clean = re.sub(r'^#{1,3}\s+', '', para)
                    clean = re.sub(r'^[-*]\s+', '', clean)
                    clean = re.sub(r'^\d+\.\s+', '', clean)
                    # 用 execCommand 插入文本
                    page.evaluate("""(txt) => {
                        const ed = document.querySelector('div[class*="FeEditorApp-"][contenteditable="true"]');
                        if (ed) { ed.focus(); document.execCommand('insertText', false, txt); }
                    }""", clean)
                    # 插入换行
                    page.evaluate("""() => {
                        const ed = document.querySelector('div[class*="FeEditorApp-"][contenteditable="true"]');
                        if (ed) { ed.focus(); document.execCommand('insertParagraph', false); }
                    }""")
                    time.sleep(0.2)


    def _insert_image_inline(self, page, image_path: str, alt_text: str = ""):
        try:
            img_btn = page.locator(SEL_IMAGE_BUTTON).first
            if img_btn.count() == 0:
                img_btn = page.locator('button:has-text("图片")').first
            if img_btn.count() == 0:
                print("未找到图片按钮，尝试直接上传")
                self._direct_file_upload(page, image_path)
                return

            img_btn.click()
            try:
                page.wait_for_selector(SEL_FILE_INPUT, state='attached', timeout=5000)
            except Exception:
                pass

            local_tab = page.locator('text=本地上传, tab:has-text("本地")').first
            if local_tab.count() > 0:
                local_tab.click()
                time.sleep(0.5)

            file_input = page.locator(SEL_FILE_INPUT).first
            if file_input.count() > 0:
                file_input.set_input_files(image_path)
                page.wait_for_load_state('networkidle', timeout=15000)
            else:
                self._direct_file_upload(page, image_path)

            caption_input = page.locator(SEL_IMAGE_CAPTION).first
            if caption_input.count() > 0 and alt_text:
                caption_input.fill(alt_text[:50])
                time.sleep(0.3)

            confirm_btn = page.locator(SEL_CONFIRM_BUTTON).first
            if confirm_btn.count() > 0:
                confirm_btn.click()
                time.sleep(1)

            print(f"图片上传成功: {alt_text[:30] if alt_text else image_path}")
        except Exception as e:
            print(f"图片上传失败: {e}, 尝试备用方式")
            try:
                self._direct_file_upload(page, image_path)
            except Exception as e2:
                print(f"备用上传也失败: {e2}")

    def _direct_file_upload(self, page, image_path: str):
        file_inputs = page.locator(SEL_FILE_INPUT)
        for i in range(file_inputs.count()):
            fi = file_inputs.nth(i)
            try:
                fi.set_input_files(image_path)
                try:
                    page.wait_for_load_state('networkidle', timeout=15000)
                except Exception:
                    pass
                return
            except Exception:
                continue
        print("所有文件输入框均不可用")

    def _upload_cover_image(self, page, image_path: str):
        try:
            cover_btn = page.locator(SEL_COVER_ENTRY).first
            if cover_btn.count() > 0:
                cover_btn.click()
                time.sleep(1)

            upload_btn = page.locator(SEL_COVER_UPLOAD).first
            if upload_btn.count() > 0:
                upload_btn.click()
                time.sleep(0.5)

            file_input = page.locator(SEL_FILE_INPUT).first
            file_input.set_input_files(image_path)
            page.wait_for_load_state('networkidle', timeout=15000)

            confirm_btn = page.locator(SEL_CONFIRM_BUTTON).first
            if confirm_btn.count() > 0:
                confirm_btn.click()
                time.sleep(1)

            print("封面图设置成功")
        except Exception as e:
            print(f"封面图设置失败: {e}")

    def _check_login_required(self, page) -> bool:
        current_url = page.url
        if "login" in current_url:
            return True
        if "passport" in current_url:
            return True
        if "register" in current_url:
            return True
        if page.locator(SEL_LOGIN_INPUTS).count() > 0:
            return True
        if page.locator(SEL_LOGIN_CONTAINER).count() > 0:
            return True
        if page.locator(SEL_TITLE_INPUT).count() == 0 and "/edit" not in current_url:
            return True
        return False

    def _manual_login(self, page, context):
        print("请在浏览器中完成登录...")
        print("登录后按回车继续...")
        input()
        cookies = context.cookies()
        self.cookies_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.cookies_file, 'w', encoding='utf-8') as f:
            json.dump(cookies, f)
        print("Cookies已保存")

    def _add_tags(self, page, tags: List[str]):
        if not tags:
            return
        tag_input = page.locator(SEL_TAG_INPUT)
        if tag_input.count() == 0:
            # 新版编辑页未发现标签输入框（标签可能在发布弹窗中设置），跳过不阻塞流程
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

    def _set_cover(self, page, image_path: str):
        self._upload_cover_image(page, image_path)

    def _insert_table(self, page, markdown_table: str):
        rows = markdown_table.strip().split('\n')
        rows = [r for r in rows if not re.match(r'^[\s|:-]+$', r)]
        if len(rows) < 2:
            return
        for row in rows:
            cells = [c.strip() for c in row.split('|') if c.strip()]
            page.keyboard.type(' | '.join(cells))
            page.keyboard.press('Enter')
            time.sleep(0.2)
