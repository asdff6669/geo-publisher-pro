# -*- coding: utf-8 -*-
"""博客园（cnblogs）发布器 —— 基于官方 MetaWeblog XML-RPC API。

凭据通过环境变量配置（config/settings.py 已 load_dotenv，放 .env 即可）：
    CNBLOGS_BLOGNAME  博客园博客名（如 https://www.cnblogs.com/xxx/ 中的 xxx）
    CNBLOGS_TOKEN     博客园访问令牌（个人设置 -> 其他设置 -> MetaWeblog 访问令牌）

约定（与 publishers/baijiahao.py 一致）：
    publish() 返回 dict，至少含：
        status   published / draft / failed / not_configured
        message  中文友好提示
        url      发布后的文章链接（草稿时可能为空）
        time     %Y-%m-%d %H:%M:%S
"""
import os
import re
import time
import socket
import threading
import xmlrpc.client
from typing import Dict, List, Optional

try:
    from core.account_manager import AccountManager
except ImportError:  # account_manager 由并行工程师实现，未就绪时回退环境变量
    AccountManager = None

TIMEOUT_SECONDS = 30


def _submit_indexnow_async(url: str) -> None:
    """发完博客园文章后，火苗式提交到 IndexNow；失败入队重试。

    用 daemon 线程隔离主流程，绝不抛异常到 publish()。
    """
    try:
        from core.index_submit import submit_url, enqueue_failed_url
        result = submit_url(url)
        if not result.get("ok"):
            err = f"{result.get('status_code')} {result.get('error', '')}".strip()
            enqueue_failed_url(url, last_error=err)
    except Exception as e:  # 提交模块/网络异常仅记日志，不影响发布结果
        print(f'[cnblogs] IndexNow 提交异常（已忽略）: {e}')


def _make_server_proxy(blogname: str) -> xmlrpc.client.ServerProxy:
    """创建带 30s 超时的 XML-RPC ServerProxy。

    必须继承 SafeTransport：显式传入普通 Transport 时 xmlrpc 会对
    https 地址建立明文 HTTP 连接，被服务器 302 跳转导致 ProtocolError。
    """
    endpoint = f"https://rpc.cnblogs.com/metaweblog/{blogname}"

    class _TimeoutTransport(xmlrpc.client.SafeTransport):
        def make_connection(self, host):
            conn = super().make_connection(host)
            conn.timeout = TIMEOUT_SECONDS
            return conn

    return xmlrpc.client.ServerProxy(endpoint, transport=_TimeoutTransport())


def _inline_md_to_html(text: str) -> str:
    """行内元素转换：粗体、斜体、行内代码、链接，并做 HTML 转义。"""
    # 先转义 HTML 特殊字符
    text = (text.replace('&', '&amp;')
                .replace('<', '&lt;')
                .replace('>', '&gt;'))
    # 行内代码
    text = re.sub(r'`([^`]+)`', r'<code>\1</code>', text)
    # 粗体
    text = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', text)
    # 斜体（单星号，避免与粗体冲突）
    text = re.sub(r'(?<!\*)\*([^*]+)\*(?!\*)', r'<em>\1</em>', text)
    # 链接 [text](url)（图片占位符已在上游剔除）
    text = re.sub(r'\[([^\]]+)\]\((https?://[^)]+)\)', r'<a href="\2">\1</a>', text)
    return text


def md_to_html(content: str) -> str:
    """简单的 markdown -> HTML 转换。

    支持：# ~ #### 标题、**粗体**、*斜体*、`行内代码`、链接、
    无序/有序列表、| 表格 |、--- 分隔线、\n\n 分段。
    图片占位符 ![alt](IMAGE_PLACEHOLDER_x) 及普通图片引用一律剔除（第一版不发图）。
    """
    # 剔除图片引用（含 IMAGE_PLACEHOLDER 占位符），保留 alt 说明
    content = re.sub(r'!\[([^\]]*)\]\([^)]+\)', lambda m: f'（图：{m.group(1)}）' if m.group(1) else '', content)

    html_parts: List[str] = []
    paragraphs = re.split(r'\n\s*\n', content)

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue

        # 分隔线
        if re.match(r'^-{3,}$', para):
            html_parts.append('<hr />')
            continue

        # 标题
        m = re.match(r'^(#{1,4})\s+(.*)$', para)
        if m:
            level = len(m.group(1))
            html_parts.append(f'<h{level}>{_inline_md_to_html(m.group(2).strip())}</h{level}>')
            continue

        # 表格（含 | 且至少两行，第二行为分隔行）
        lines = para.split('\n')
        if len(lines) >= 2 and '|' in lines[0] and re.match(r'^[\s|:\-]+$', lines[1].strip()):
            rows = [l.strip().strip('|') for l in lines if not re.match(r'^[\s|:\-]+$', l.strip())]
            table_html = ['<table border="1" cellspacing="0" cellpadding="6">']
            for ri, row in enumerate(rows):
                cells = [c.strip() for c in row.split('|')]
                tag = 'th' if ri == 0 else 'td'
                cells_html = ''.join(f'<{tag}>{_inline_md_to_html(c)}</{tag}>' for c in cells)
                table_html.append(f'<tr>{cells_html}</tr>')
            table_html.append('</table>')
            html_parts.append('\n'.join(table_html))
            continue

        # 无序列表
        if all(re.match(r'^\s*[-*]\s+', l) for l in lines):
            items = ''.join(
                '<li>' + _inline_md_to_html(re.sub(r'^\s*[-*]\s+', '', l)) + '</li>'
                for l in lines
            )
            html_parts.append(f'<ul>{items}</ul>')
            continue

        # 有序列表
        if all(re.match(r'^\s*\d+\.\s+', l) for l in lines):
            items = ''.join(
                '<li>' + _inline_md_to_html(re.sub(r'^\s*\d+\.\s+', '', l)) + '</li>'
                for l in lines
            )
            html_parts.append(f'<ol>{items}</ol>')
            continue

        # 普通段落（段内换行转 <br/>）
        body = '<br/>\n'.join(_inline_md_to_html(l.strip()) for l in lines if l.strip())
        html_parts.append(f'<p>{body}</p>')

    return '\n'.join(html_parts)


class CnblogsPublisher:
    """博客园发布器，走 MetaWeblog XML-RPC（无需浏览器/登录态截图）。"""

    def __init__(self, client_id=None):
        self.client_id = client_id
        # 凭据优先级：账号矩阵（AccountManager） > 环境变量默认值（.env）
        # client_id 为 None 时 AccountManager 回退 default，行为与旧环境变量逻辑一致
        blogname, token = '', ''
        if AccountManager is not None:
            creds = AccountManager().get_api_credentials(client_id, 'cnblogs')
            if creds:
                blogname = str(creds.get('blogname') or '').strip()
                token = str(creds.get('token') or '').strip()
        if not blogname or not token:
            # 环境变量回退（保持旧行为）
            blogname = blogname or os.getenv('CNBLOGS_BLOGNAME', '').strip()
            token = token or os.getenv('CNBLOGS_TOKEN', '').strip()
        self.blogname = blogname
        self.token = token

    def _base_result(self, title: str, status: str = 'failed') -> Dict:
        return {
            'platform': 'cnblogs',
            'title': title,
            'status': status,
            'url': '',
            'time': time.strftime('%Y-%m-%d %H:%M:%S'),
        }

    def publish(self, title: str, content: str, tags: List[str],
                images: List[str] = None, auto_publish: bool = True) -> Dict:
        result = self._base_result(title)

        # 1. 凭据检查
        if not self.blogname or not self.token:
            result['status'] = 'not_configured'
            result['message'] = '请在账号矩阵页为该类目配置博客园凭据，或在 .env 配置默认值'
            return result

        # 2. 图片占位符处理（第一版不发图，API 传图走 metaWeblog.newMediaObject 较复杂）
        had_images = bool(re.search(r'!\[[^\]]*\]\([^)]+\)', content)) or bool(images)
        html_body = md_to_html(content)

        post = {
            'title': title,
            'description': html_body,
            'categories': list(tags or []),
            'mt_keywords': ','.join(tags or []),
        }

        try:
            server = _make_server_proxy(self.blogname)
            # 博客园约定：blogid 与 username 均为 blogname，password 为访问令牌
            post_id = server.metaWeblog.newPost(
                self.blogname, self.blogname, self.token, post, bool(auto_publish)
            )
        except xmlrpc.client.Fault as e:
            result['message'] = self._friendly_fault(e)
            return result
        except (socket.timeout, TimeoutError):
            result['message'] = f'请求博客园 XML-RPC 超时（{TIMEOUT_SECONDS}s），请稍后重试。'
            return result
        except Exception as e:
            result['message'] = f'发布失败：{type(e).__name__}: {e}'
            return result

        img_note = '（原文包含图片占位符，第一版未上传图片，已在正文中剔除）' if had_images else ''

        # 3. 通过 getPost 取回 permalink
        permalink = ''
        try:
            server = _make_server_proxy(self.blogname)
            post_info = server.metaWeblog.getPost(str(post_id), self.blogname, self.token)
            permalink = post_info.get('link') or post_info.get('permalink') or post_info.get('url') or ''
        except Exception as e:
            print(f'[cnblogs] 获取 permalink 失败（不影响发布结果）: {e}')

        if auto_publish:
            result['status'] = 'published'
            result['url'] = permalink
            result['message'] = f'发布成功{img_note}。'
            # 立即（异步）提交到 IndexNow：让文章 24h 内进 Bing 索引
            # daemon 线程隔离，绝不阻塞主流程，绝不抛异常
            if permalink:
                try:
                    threading.Thread(
                        target=_submit_indexnow_async,
                        args=(permalink,),
                        daemon=True,
                    ).start()
                except Exception as e:
                    print(f'[cnblogs] 启动 IndexNow 线程失败（已忽略）: {e}')
        else:
            result['status'] = 'draft'
            result['url'] = permalink
            result['message'] = f'auto_publish=False，已保存为博客园草稿{img_note}。'
        return result

    @staticmethod
    def _friendly_fault(e: xmlrpc.client.Fault) -> str:
        """把 XML-RPC Fault 转成中文友好提示。"""
        msg = f'博客园接口返回错误（Fault {e.faultCode}）：{e.faultString}'
        low = (e.faultString or '').lower()
        if 'password' in low or 'token' in low or 'auth' in low or 'denied' in low or '用户' in (e.faultString or ''):
            msg += '。疑似访问令牌错误或已过期，请到博客园 个人设置 -> 其他设置 重新获取 MetaWeblog 访问令牌并更新 .env 的 CNBLOGS_TOKEN。'
        elif 'blogname' in low or 'blog' in low and 'not' in low:
            msg += '。疑似 CNBLOGS_BLOGNAME 配置错误，请确认与博客园博客地址一致。'
        return msg


if __name__ == '__main__':
    # 自检块：不发起真实发布，仅验证凭据配置状态
    p = CnblogsPublisher()
    if not p.blogname or not p.token:
        print('[cnblogs 自检] 凭据未配置，按以下步骤启用：')
        print('  1. 登录博客园 -> 个人设置 -> 其他设置，找到 MetaWeblog 访问令牌；')
        print('  2. 在项目根目录 .env 中添加：')
        print('       CNBLOGS_BLOGNAME=你的博客名（www.cnblogs.com/<博客名>/）')
        print('       CNBLOGS_TOKEN=MetaWeblog访问令牌')
        print('  3. 重新启动服务后，publish() 即可正常工作（无需浏览器、无需 cookies）。')
    else:
        print(f'[cnblogs 自检] 凭据已配置：blogname={p.blogname}（token 已设置，未做真实发布测试）')
    # md 转换冒烟测试（纯本地，无网络）
    demo = '## 测试标题\n\n这是**粗体**段落。\n\n- 项目一\n- 项目二\n\n![示例图](IMAGE_PLACEHOLDER_1)\n\n| A | B |\n|---|---|\n| 1 | 2 |'
    print('[cnblogs 自检] md_to_html 冒烟测试输出：')
    print(md_to_html(demo))
