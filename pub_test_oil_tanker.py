# -*- coding: utf-8 -*-
"""油罐车内容一键发布到博客园(svccs/youguanche)"""
import sys
import json
import logging
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(name)s: %(message)s')

from publishers.cnblogs import CnblogsPublisher

CONTENT_ID = "content_test_oil_tanker_buying_guide"
CLIENT_ID = "youguanche"
PLATFORM = "cnblogs"

cf = Path(__file__).parent / "data" / "contents" / (CONTENT_ID + ".json")
d = json.load(open(cf, "r", encoding="utf-8"))
c = d.get("content", {})
title = c.get("title", "")
body = c.get("full_text", c.get("content", ""))
keywords = c.get("keywords", [])

print(f"[pub] 内容ID: {CONTENT_ID}")
print(f"[pub] client_id: {CLIENT_ID} (博客园号 svccs)")
print(f"[pub] 标题: {title}")
print(f"[pub] 正文长度: {len(body)}")
print(f"[pub] 关键词: {keywords}")
print(f"[pub] 一键发布(auto_publish=True)...\n")

pub = CnblogsPublisher(client_id=CLIENT_ID)
print(f"[pub] blogname={pub.blogname} token长度={len(pub.token or '')}")
result = pub.publish(title=title, content=body, tags=keywords, auto_publish=True)

print("\n" + "=" * 70)
print("[pub] 发布结果:")
for k, v in result.items():
    print(f"  {k}: {v}")
