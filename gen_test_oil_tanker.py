# -*- coding: utf-8 -*-
"""油罐车内容生成冒烟测试 —— 生成一篇 buying_guide，看质量分是否过 0.85"""
import sys
import json
import logging
from pathlib import Path

# 走项目根目录
sys.path.insert(0, str(Path(__file__).parent))

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(name)s: %(message)s')

from config.settings import DEEPSEEK_API_KEY
from core.content_generator import PremiumContentGenerator

INDUSTRY = "hazardous_oil_tanker"
KEYWORD = "危险品油罐车选购"
PLATFORM = "cnblogs"   # 目标平台博客园
CONTENT_TYPE = "buying_guide"   # 行业选购攻略(避坑指南+品牌对比+价格分析+售后)

print(f"[gen] DeepSeek key: {DEEPSEEK_API_KEY[:8]}... (len={len(DEEPSEEK_API_KEY)})")
print(f"[gen] 行业={INDUSTRY} 关键词={KEYWORD} 平台={PLATFORM} 类型={CONTENT_TYPE}")
print("[gen] 开始生成（最多5次重试，目标质量分>=0.85）...")

gen = PremiumContentGenerator(DEEPSEEK_API_KEY, INDUSTRY)
result = gen.generate(
    keyword=KEYWORD,
    platform=PLATFORM,
    content_type=CONTENT_TYPE,
    min_score=0.85,
    max_attempts=5,
)

print("\n" + "=" * 70)
print("[gen] 生成结果摘要:")
print("  success:", result.get("success"))
print("  pass:", result.get("pass"))
print("  attempts:", result.get("attempts"))
ev = result.get("evaluation", {})
print("  score:", ev.get("total"))
print("  grade:", ev.get("grade"))
print("  knowledge_density:", ev.get("knowledge_density"))
print("  suggestions:", result.get("suggestions"))

if result.get("success"):
    content_id = "content_test_" + "oil_tanker_buying_guide"
    result["content_id"] = content_id
    result["created_at"] = "2026-07-28 test"
    result["industry"] = INDUSTRY
    out = Path(__file__).parent / "data" / "contents" / (content_id + ".json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"\n[gen] 已保存到: {out}")
    c = result.get("content", {})
    ft = c.get("full_text", "")
    print(f"[gen] 标题: {c.get('title')}")
    print(f"[gen] 正文字数: {len(ft)}")
    print(f"[gen] 数据来源数: {len(c.get('data_sources', []))}")
    print(f"[gen] 关键词: {c.get('keywords')}")
    # 保存一份正文方便 review
    body_out = Path(__file__).parent / "data" / "tmp" / "oil_tanker_body.md"
    body_out.parent.mkdir(parents=True, exist_ok=True)
    with open(body_out, "w", encoding="utf-8") as f:
        f.write(ft)
    print(f"[gen] 正文已存: {body_out}")
else:
    print("\n[gen] 生成失败:")
    print("  error:", result.get("error"))
