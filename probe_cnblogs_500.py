# -*- coding: utf-8 -*-
"""博客园 500 排查：极简 ASCII 消息 + 短中文，定位是标题/正文/编码哪个触发 500"""
import sys
import logging
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
logging.basicConfig(level=logging.WARNING)

from publishers.cnblogs import CnblogsPublisher

pub = CnblogsPublisher(client_id="youguanche")
print(f"blogname={pub.blogname} token_len={len(pub.token or '')}")

# 测试1: 极简纯英文(排除编码)
print("\n--- 测试1: 纯英文短标题+短正文(草稿) ---")
r1 = pub.publish(
    title="[test] hello cnblogs api check",
    content="This is a minimal API connectivity test. Short plain text body.",
    tags=["test"],
    auto_publish=False,  # 草稿,不污染博客
)
print("结果:", r1.get("status"), "|", r1.get("message"), "| url=", r1.get("url"))

# 测试2: 短中文(排除正文长度/复杂HTML)
print("\n--- 测试2: 短中文标题+短中文正文(草稿) ---")
r2 = pub.publish(
    title="接口连通性测试",
    content="这是一段简短的中文测试正文,用于验证 XML-RPC 是否能正常接收中文。",
    tags=["测试"],
    auto_publish=False,
)
print("结果:", r2.get("status"), "|", r2.get("message"), "| url=", r2.get("url"))

# 测试3: 带上标 ³ 的标题(定位是否特殊字符触发)
print("\n--- 测试3: 带上标³的标题(草稿) ---")
r3 = pub.publish(
    title="容积30m³测试",
    content="测试上标字符是否触发500。",
    tags=["测试"],
    auto_publish=False,
)
print("结果:", r3.get("status"), "|", r3.get("message"), "| url=", r3.get("url"))
