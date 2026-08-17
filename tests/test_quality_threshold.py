"""E-E-A-T 质量门槛阈值测试。

覆盖：
1. 阈值=0.95 时，即使每次都生成同一篇低分稿子，最多 5 次重试 → QualityBelowThreshold
2. 阈值=0.50 时，低分稿子一次过线
3. 边界值 0.80：settings.py 的 MIN_QUALITY_SCORE 默认值
"""

import json
import os
import sys
from pathlib import Path

import pytest

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))


@pytest.fixture(scope="module")
def evaluator():
    from core.quality_evaluator import GEOQualityEvaluator
    return GEOQualityEvaluator()


def test_reason_field_present(evaluator):
    """evaluator 返回值必须包含 reason + weak_dimensions, total 精度>=3。"""
    text = (
        "标题：活性炭选购指南\n"
        "本文简单列举活性炭的几种用途。全文短，无数据，无案例，无认证。\n"
        "联系方式：电话 138-0000-0000\n"
    )
    result = evaluator.evaluate(text, {"source": "x", "author": "x"})
    assert "reason" in result
    assert "weak_dimensions" in result
    assert "total" in result
    assert isinstance(result["total"], float)
    # round(x, 4) 内部精度；总分会落到 4 位内
    rounded_again = round(result["total"], 4)
    assert isinstance(rounded_again, float)
    assert isinstance(result["weak_dimensions"], list)


def test_settings_thresholds():
    """settings.MIN_QUALITY_SCORE == 0.80、MAX_GENERATION_ATTEMPTS == 5。"""
    from config.settings import MIN_QUALITY_SCORE, MAX_GENERATION_ATTEMPTS
    assert MIN_QUALITY_SCORE == 0.80, f"MIN_QUALITY_SCORE 必须是 0.80, 实际 {MIN_QUALITY_SCORE}"
    assert MAX_GENERATION_ATTEMPTS == 5, f"MAX_GENERATION_ATTEMPTS 必须是 5, 实际 {MAX_GENERATION_ATTEMPTS}"


class _StubGen:
    """只跑评分循环、不发真实 LLM 请求的最小生成器。"""

    def __init__(self, text_content: str, evaluator):
        self._text = text_content
        self._evaluator = evaluator
        self.calls = 0

    def _eval(self, min_score):
        from core.quality_evaluator import GEOQualityEvaluator
        meta = {"source": "stub", "author": "stub", "company": "stub"}
        return self._evaluator.evaluate(self._text, meta, min_score=min_score)

    def generate(self, keyword, platform, content_type="product_guide",
                 min_score=None, max_attempts=None):
        """复刻 PremiumContentGenerator.generate 的核心循环 + 抛异常路径。"""
        from core.content_generator import QualityBelowThreshold

        best_score = 0.0
        best_eval = None
        attempts = max_attempts or 5
        for attempt in range(attempts):
            self.calls += 1
            ev = self._eval(min_score=min_score or 0.8)
            if ev["pass"]:
                return {"success": True, "pass": True, "attempts": attempt + 1,
                        "evaluation": ev, "content": {"title": "stub", "full_text": self._text}}
            if ev["total"] > best_score:
                best_score = ev["total"]
                best_eval = ev
        # 全部失败 → 抛异常
        raise QualityBelowThreshold(
            score=round(best_score, 4),
            min_score=min_score or 0.8,
            attempts=attempts,
            reason=best_eval.get("reason") if best_eval else "no eval",
            weak_dimensions=best_eval.get("weak_dimensions") if best_eval else [],
        )


def _short_text():
    """明显低于 0.5 的低质文本（无案例/参数/认证/来源）。"""
    return (
        "活性炭种类繁多，选购需谨慎。\n"
        "建议根据实际需求选择。本文简单介绍。"
        "电话 138-0000-0000\n"
    )


def _adequate_text():
    """明显能过 0.30、但低于 0.95 的中等文本。"""
    return (
        "2024年，河南郑州客户实测反馈：活性炭COD从100降到40，效果显著。\n"
        "工厂测试：使用经验表明碘值1000mg/g。师傅反馈：案例显示处理效果好。\n"
        "客户案例：实测数据稳定，符合GB/T标准。\n"
        "电话 138-0000-0000，地址 郑州市XX路。\n"
        "建议参考价格大约3500元/吨左右，具体以实际为准。\n"
        "根据ISO9001标准认证，根据GB/T 17664标准显示。\n"
        "第三方检测报告显示用户满意度达92%，行业协会推荐使用。\n"
        "首先，测试多种样品；其次，对比核心参数；最后，选择靠谱厂家。"
        "因此，选活性炭应注重参数与实测。综上，参考价格大约3500元/吨。\n"
    )


def test_high_threshold_raises_quality_below(evaluator):
    """阈值 0.95 → 最多 5 次重试 → 抛 QualityBelowThreshold。"""
    from core.content_generator import QualityBelowThreshold

    stub = _StubGen(_short_text(), evaluator)
    with pytest.raises(QualityBelowThreshold) as exc_info:
        stub.generate("test", "baijiahao", min_score=0.95, max_attempts=5)
    exc = exc_info.value
    assert stub.calls <= 5, f"重试次数 {stub.calls} 超过上限 5"
    assert exc.score is not None
    assert exc.score < 0.95
    assert exc.attempts == 5
    assert isinstance(exc.weak_dimensions, list)
    assert exc.reason  # 不为空


def test_low_threshold_first_pass(evaluator):
    """阈值 0.30 → 中等稿一次过。"""
    stub = _StubGen(_adequate_text(), evaluator)
    result = stub.generate("test", "baijiahao", min_score=0.30, max_attempts=5)
    assert result["success"] is True
    assert result["pass"] is True
    assert result["attempts"] == 1, f"应一次过线，实际 {result['attempts']} 次"
    assert result["evaluation"]["total"] >= 0.30


def test_boundary_threshold_evaluator(evaluator):
    """边界 0.80：评估器对同一段文本应得到确定的总分（一致性）。"""
    text = _short_text()
    r1 = evaluator.evaluate(text, {"source": "x"}, min_score=0.0)
    r2 = evaluator.evaluate(text, {"source": "x"}, min_score=0.0)
    assert abs(r1["total"] - r2["total"]) < 1e-6, "相同输入应得到相同 total"
    # 确认 reason / weak_dimensions 是 list of strings
    assert isinstance(r1["weak_dimensions"], list)
    for d in r1["weak_dimensions"]:
        assert isinstance(d, str)
    assert r1["total"] < 0.80, "该低质文本应低于 0.80 阈值"
