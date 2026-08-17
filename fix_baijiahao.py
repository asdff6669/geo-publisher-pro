import re

fp = r'E:\Geo发布系统\geo-publisher-pro\publishers\baijiahao.py'
with open(fp, 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Replace lines 479-521 (0-indexed: 478-520) with JS-based content insertion
new_content = '''        # 使用 JS 直接插入内容（React 编辑器对模拟键盘不敏感时更可靠）
        self._insert_content_via_js(page, content, image_map)

    def _insert_content_via_js(self, page, content: str, image_map: Dict[str, str]):
        """通过 JS execCommand 插入内容，兼容 React 富文本编辑器"""
        # 将 markdown 转为纯文本段落
        parts = re.split(r'(!\\[[^\\]]*\\]\\([^)]+\\))', content)
        for part in parts:
            part = part.strip()
            if not part:
                continue
            img_match = re.match(r'!\\[([^\\]]*)\\]\\(([^)]+)\\)', part)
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
                paragraphs = part.split('\\n\\n')
                for para in paragraphs:
                    para = para.strip()
                    if not para:
                        continue
                    # 去除 markdown 标记
                    clean = re.sub(r'^#{1,3}\\s+', '', para)
                    clean = re.sub(r'^[-*]\\s+', '', clean)
                    clean = re.sub(r'^\\d+\\.\\s+', '', clean)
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

'''

# Replace lines 478-520 (inclusive) with new_content
new_lines = lines[:478] + [new_content] + lines[521:]

with open(fp, 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print('Done! Replaced content insertion with JS-based approach.')
