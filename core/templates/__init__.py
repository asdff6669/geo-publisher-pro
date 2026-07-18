# GEO Publisher Pro - Professional HTML Templates
# Generates styled HTML articles for various platforms

from typing import Dict, List, Optional
from datetime import datetime
import re


class ArticleTemplate:
    """Professional article template with CSS styling."""

    # Color schemes for different platforms/themes
    THEMES = {
        'wechat': {
            'primary': '#07c160',
            'secondary': '#1aad19',
            'accent': '#ff6b35',
            'bg': '#f7f7f7',
            'card_bg': '#ffffff',
            'text': '#333333',
            'text_light': '#666666',
            'border': '#e5e5e5',
            'quote_bg': '#f0f9eb',
            'quote_border': '#07c160',
            'table_header': '#07c160',
            'table_row_alt': '#f9f9f9',
        },
        'baijiahao': {
            'primary': '#3385ff',
            'secondary': '#1a73e8',
            'accent': '#ff4444',
            'bg': '#f5f6f7',
            'card_bg': '#ffffff',
            'text': '#1f2328',
            'text_light': '#5f6368',
            'border': '#d0d7de',
            'quote_bg': '#f6f8fa',
            'quote_border': '#3385ff',
            'table_header': '#3385ff',
            'table_row_alt': '#f6f8fa',
        },
        'zhihu': {
            'primary': '#0084ff',
            'secondary': '#0066cc',
            'accent': '#ff6f00',
            'bg': '#f6f6f6',
            'card_bg': '#ffffff',
            'text': '#1a1a1a',
            'text_light': '#8590a6',
            'border': '#ebebeb',
            'quote_bg': '#f4f8fb',
            'quote_border': '#0084ff',
            'table_header': '#0084ff',
            'table_row_alt': '#fafafa',
        },
        'dark': {
            'primary': '#00d4aa',
            'secondary': '#00b894',
            'accent': '#fdcb6e',
            'bg': '#1a1a2e',
            'card_bg': '#16213e',
            'text': '#eaeaea',
            'text_light': '#a0a0a0',
            'border': '#2d3748',
            'quote_bg': '#1e2a3a',
            'quote_border': '#00d4aa',
            'table_header': '#00d4aa',
            'table_row_alt': '#1a2332',
        }
    }

    @classmethod
    def render_article(cls, content_data: Dict, theme: str = 'wechat',
                       platform: str = 'wechat', images: List[str] = None) -> str:
        """Render a full article with professional styling."""
        colors = cls.THEMES.get(theme, cls.THEMES['wechat'])

        title = content_data.get('title', '无标题')
        summary = content_data.get('summary', '')
        body = content_data.get('content', '')
        faq = content_data.get('faq', [])
        data_sources = content_data.get('data_sources', [])
        trust_signals = content_data.get('trust_signals', [])
        author = content_data.get('author', '行业专家')

        # Build HTML sections
        sections = []

        # Header with title
        sections.append(cls._render_header(title, summary, author, colors))

        # Table of contents
        sections.append(cls._render_toc(body, colors))

        # Main content body
        sections.append(cls._render_body(body, colors))

        # FAQ section
        if faq:
            sections.append(cls._render_faq(faq, colors))

        # Trust signals
        if trust_signals:
            sections.append(cls._render_trust_signals(trust_signals, colors))

        # Data sources
        if data_sources:
            sections.append(cls._render_data_sources(data_sources, colors))

        # Footer
        sections.append(cls._render_footer(colors))

        # Combine everything
        html = cls._wrap_html('\n'.join(sections), colors, platform)
        return html

    @classmethod
    def _render_header(cls, title: str, summary: str, author: str, colors: Dict) -> str:
        return f"""
    <div class="article-header">
        <h1 class="article-title">{title}</h1>
        <div class="article-meta">
            <span class="author">{author}</span>
            <span class="date">{datetime.now().strftime("%Y-%m-%d")}</span>
        </div>
        <div class="article-summary">
            <p>{summary}</p>
        </div>
    </div>"""

    @classmethod
    def _render_toc(cls, body: str, colors: Dict) -> str:
        """Generate table of contents from content headers."""
        headers = re.findall(r'^#{2,3}\s+(.+)$', body, re.MULTILINE)
        if not headers:
            return ''

        toc_items = []
        for h in headers:
            anchor = h.lower().replace(' ', '-').replace('？', '').replace('，', '').replace('、', '')
            toc_items.append(f'<li><a href="#{anchor}">{h}</a></li>')

        return f"""
    <div class="toc">
        <div class="toc-title">📋 目录</div>
        <ul class="toc-list">
            {''.join(toc_items)}
        </ul>
    </div>"""

    @classmethod
    def _render_body(cls, body: str, colors: Dict) -> str:
        """Render main content with proper HTML formatting."""
        html = body

        # Headers
        html = re.sub(r'^### (.+)$', r'<h3 class="section-subheader">\1</h3>', html, flags=re.MULTILINE)
        html = re.sub(r'^## (.+)$', r'<h2 class="section-header">\1</h2>', html, flags=re.MULTILINE)

        # Bold text
        html = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', html)

        # Italic text
        html = re.sub(r'\*(.+?)\*', r'<em>\1</em>', html)

        # Lists
        html = re.sub(r'^- (.+)$', r'<li class="bullet-item">\1</li>', html, flags=re.MULTILINE)
        html = re.sub(r'^\d+\. (.+)$', r'<li class="numbered-item">\1</li>', html, flags=re.MULTILINE)

        # Tables
        html = cls._convert_tables(html)

        # Blockquotes
        html = re.sub(r'^> (.+)$', r'<blockquote class="highlight-quote">\1</blockquote>', html, flags=re.MULTILINE)

        # Paragraphs
        paragraphs = html.split('\n\n')
        formatted = []
        for p in paragraphs:
            p = p.strip()
            if not p:
                continue
            if p.startswith('<'):
                formatted.append(p)
            else:
                formatted.append(f'<p>{p}</p>')

        return f'<div class="article-body">\n{"\n".join(formatted)}\n</div>'

    @classmethod
    def _convert_tables(cls, text: str) -> str:
        """Convert markdown tables to styled HTML tables."""
        lines = text.split('\n')
        result = []
        in_table = False
        table_rows = []

        for line in lines:
            if '|' in line and line.strip().startswith('|'):
                if not in_table:
                    in_table = True
                    table_rows = []
                table_rows.append(line)
            else:
                if in_table:
                    result.append(cls._render_table(table_rows))
                    in_table = False
                    table_rows = []
                result.append(line)

        if in_table:
            result.append(cls._render_table(table_rows))

        return '\n'.join(result)

    @classmethod
    def _render_table(cls, rows: List[str]) -> str:
        """Render a single table."""
        data_rows = [r for r in rows if not re.match(r'^[\s|:-]+$', r)]
        if len(data_rows) < 2:
            return '\n'.join(rows)

        header_cells = [c.strip() for c in data_rows[0].split('|') if c.strip()]
        body_rows = data_rows[1:]

        html = ['<div class="table-wrapper">', '<table class="data-table">', '<thead>', '<tr>']
        for cell in header_cells:
            html.append(f'<th>{cell}</th>')
        html.extend(['</tr>', '</thead>', '<tbody>'])

        for i, row in enumerate(body_rows):
            cells = [c.strip() for c in row.split('|') if c.strip()]
            html.append(f'<tr class="{"alt" if i % 2 == 1 else ""}">')
            for cell in cells:
                html.append(f'<td>{cell}</td>')
            html.append('</tr>')

        html.extend(['</tbody>', '</table>', '</div>'])
        return '\n'.join(html)

    @classmethod
    def _render_faq(cls, faq: List[Dict], colors: Dict) -> str:
        """Render FAQ section."""
        items = []
        for i, item in enumerate(faq):
            q = item.get('question', '')
            a = item.get('answer', '')
            items.append(f"""
        <div class="faq-item">
            <div class="faq-question">
                <span class="faq-icon">Q{i+1}</span>
                <span class="faq-text">{q}</span>
            </div>
            <div class="faq-answer">
                <span class="faq-icon-a">A</span>
                <span>{a}</span>
            </div>
        </div>""")

        return f"""
    <div class="faq-section">
        <h2 class="section-header">❓ 常见问题解答</h2>
        {''.join(items)}
    </div>"""

    @classmethod
    def _render_trust_signals(cls, signals: List[str], colors: Dict) -> str:
        """Render trust signals section."""
        items = ''.join([f'<span class="trust-badge">✓ {s}</span>' for s in signals])
        return f"""
    <div class="trust-section">
        <h3 class="section-subheader">🏆 权威认证</h3>
        <div class="trust-badges">{items}</div>
    </div>"""

    @classmethod
    def _render_data_sources(cls, sources: List[str], colors: Dict) -> str:
        """Render data sources section."""
        items = ''.join([f'<li>{s}</li>' for s in sources])
        return f"""
    <div class="sources-section">
        <h3 class="section-subheader">📚 数据来源</h3>
        <ul class="sources-list">{items}</ul>
    </div>"""

    @classmethod
    def _render_footer(cls, colors: Dict) -> str:
        return f"""
    <div class="article-footer">
        <p class="copyright">© {datetime.now().year} GEO Publisher Pro | 专业内容创作平台</p>
    </div>"""

    @classmethod
    def _wrap_html(cls, content: str, colors: Dict, platform: str) -> str:
        """Wrap content in full HTML document with CSS."""
        return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>GEO Article</title>
    <style>
        *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}

        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
            background: {colors['bg']};
            color: {colors['text']};
            line-height: 1.8;
            padding: 20px;
        }}

        .article-container {{
            max-width: 680px;
            margin: 0 auto;
            background: {colors['card_bg']};
            border-radius: 12px;
            box-shadow: 0 4px 20px rgba(0,0,0,0.08);
            overflow: hidden;
        }}

        /* Header */
        .article-header {{
            background: linear-gradient(135deg, {colors['primary']}, {colors['secondary']});
            color: white;
            padding: 40px 30px;
            text-align: center;
        }}

        .article-title {{
            font-size: 28px;
            font-weight: 700;
            margin-bottom: 15px;
            line-height: 1.4;
            text-shadow: 0 2px 4px rgba(0,0,0,0.2);
        }}

        .article-meta {{
            font-size: 14px;
            opacity: 0.9;
            margin-bottom: 20px;
        }}

        .article-meta span {{
            margin: 0 10px;
        }}

        .article-summary {{
            background: rgba(255,255,255,0.15);
            border-radius: 8px;
            padding: 15px 20px;
            font-size: 15px;
            line-height: 1.6;
            backdrop-filter: blur(10px);
        }}

        /* TOC */
        .toc {{
            background: {colors['quote_bg']};
            border-left: 4px solid {colors['primary']};
            margin: 20px;
            padding: 15px 20px;
            border-radius: 0 8px 8px 0;
        }}

        .toc-title {{
            font-weight: 600;
            font-size: 16px;
            margin-bottom: 10px;
            color: {colors['primary']};
        }}

        .toc-list {{
            list-style: none;
            padding-left: 0;
        }}

        .toc-list li {{
            padding: 5px 0;
            padding-left: 15px;
            position: relative;
        }}

        .toc-list li::before {{
            content: "›";
            position: absolute;
            left: 0;
            color: {colors['primary']};
            font-weight: bold;
        }}

        .toc-list a {{
            color: {colors['text']};
            text-decoration: none;
            font-size: 14px;
        }}

        .toc-list a:hover {{
            color: {colors['primary']};
        }}

        /* Body */
        .article-body {{
            padding: 30px;
        }}

        .article-body p {{
            margin-bottom: 16px;
            font-size: 16px;
            line-height: 1.8;
            text-align: justify;
        }}

        .section-header {{
            font-size: 22px;
            font-weight: 700;
            color: {colors['primary']};
            margin: 30px 0 15px;
            padding-bottom: 10px;
            border-bottom: 2px solid {colors['border']};
            position: relative;
        }}

        .section-header::after {{
            content: "";
            position: absolute;
            bottom: -2px;
            left: 0;
            width: 60px;
            height: 2px;
            background: {colors['primary']};
        }}

        .section-subheader {{
            font-size: 18px;
            font-weight: 600;
            color: {colors['text']};
            margin: 20px 0 10px;
            padding-left: 12px;
            border-left: 3px solid {colors['accent']};
        }}

        /* Lists */
        .bullet-item, .numbered-item {{
            padding: 8px 0;
            padding-left: 20px;
            position: relative;
            list-style: none;
        }}

        .bullet-item::before {{
            content: "•";
            position: absolute;
            left: 0;
            color: {colors['primary']};
            font-weight: bold;
        }}

        /* Tables */
        .table-wrapper {{
            margin: 20px 0;
            overflow-x: auto;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.06);
        }}

        .data-table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 14px;
        }}

        .data-table th {{
            background: {colors['table_header']};
            color: white;
            padding: 12px 15px;
            text-align: left;
            font-weight: 600;
        }}

        .data-table td {{
            padding: 10px 15px;
            border-bottom: 1px solid {colors['border']};
        }}

        .data-table tr.alt {{
            background: {colors['table_row_alt']};
        }}

        .data-table tr:hover {{
            background: {colors['quote_bg']};
        }}

        /* Blockquotes */
        .highlight-quote {{
            background: {colors['quote_bg']};
            border-left: 4px solid {colors['quote_border']};
            padding: 15px 20px;
            margin: 20px 0;
            border-radius: 0 8px 8px 0;
            font-style: italic;
        }}

        /* FAQ */
        .faq-section {{
            padding: 30px;
            background: {colors['bg']};
        }}

        .faq-item {{
            margin-bottom: 20px;
            background: {colors['card_bg']};
            border-radius: 8px;
            overflow: hidden;
            box-shadow: 0 2px 8px rgba(0,0,0,0.04);
        }}

        .faq-question {{
            padding: 15px 20px;
            font-weight: 600;
            display: flex;
            align-items: flex-start;
            gap: 10px;
        }}

        .faq-answer {{
            padding: 15px 20px;
            padding-left: 50px;
            color: {colors['text_light']};
            border-top: 1px solid {colors['border']};
        }}

        .faq-icon {{
            background: {colors['primary']};
            color: white;
            width: 24px;
            height: 24px;
            border-radius: 50%;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            font-size: 12px;
            font-weight: 700;
            flex-shrink: 0;
        }}

        .faq-icon-a {{
            background: {colors['accent']};
            color: white;
            width: 24px;
            height: 24px;
            border-radius: 50%;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            font-size: 12px;
            font-weight: 700;
            flex-shrink: 0;
        }}

        /* Trust Signals */
        .trust-section {{
            padding: 20px 30px;
            text-align: center;
        }}

        .trust-badges {{
            display: flex;
            flex-wrap: wrap;
            justify-content: center;
            gap: 10px;
            margin-top: 15px;
        }}

        .trust-badge {{
            background: {colors['quote_bg']};
            color: {colors['primary']};
            padding: 6px 14px;
            border-radius: 20px;
            font-size: 13px;
            font-weight: 500;
            border: 1px solid {colors['quote_border']};
        }}

        /* Sources */
        .sources-section {{
            padding: 20px 30px;
            background: {colors['bg']};
            font-size: 13px;
            color: {colors['text_light']};
        }}

        .sources-list {{
            padding-left: 20px;
            margin-top: 10px;
        }}

        .sources-list li {{
            margin-bottom: 5px;
        }}

        /* Footer */
        .article-footer {{
            padding: 20px 30px;
            text-align: center;
            border-top: 1px solid {colors['border']};
        }}

        .copyright {{
            font-size: 12px;
            color: {colors['text_light']};
        }}

        /* Responsive */
        @media (max-width: 480px) {{
            body {{ padding: 10px; }}
            .article-title {{ font-size: 22px; }}
            .article-body {{ padding: 20px; }}
            .section-header {{ font-size: 18px; }}
        }}
    </style>
</head>
<body>
    <div class="article-container">
        {content}
    </div>
</body>
</html>'''


def render_article_html(content_data: Dict, theme: str = 'wechat',
                        platform: str = 'wechat', images: List[str] = None) -> str:
    """Convenience function to render article HTML."""
    return ArticleTemplate.render_article(content_data, theme, platform, images)
