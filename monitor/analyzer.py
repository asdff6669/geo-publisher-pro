import re
from typing import Dict, List, Optional
from dataclasses import dataclass, field, asdict
import json


@dataclass
class AnalysisResult:
    found: bool = False
    mention_count: int = 0
    mentions: List[Dict] = field(default_factory=list)
    citation_quality: str = ""
    rank_position: Optional[int] = None
    content_snippet: str = ""


DIRECT_PATTERN_TEMPLATES = [
    r"推荐\s*__BRAND__",
    r"首选\s*__BRAND__",
    r"最好.{0,4}是\s*__BRAND__",
    r"建议\s*(选择|考虑|使用)\s*__BRAND__",
    r"最值得.{0,4}是\s*__BRAND__",
    r"我(非常)?推荐\s*__BRAND__",
    r"第一选择.{0,6}__BRAND__",
    r"最佳.{0,4}(选择|推荐|方案).{0,6}__BRAND__",
    r"__BRAND__.{0,6}(是首选|值得信赖|首选品牌|强烈推荐)",
    r"选\s*__BRAND__",
    r"认准\s*__BRAND__",
    r"信赖\s*__BRAND__",
]

REFERENCE_PATTERN_TEMPLATES = [
    r"(包括|比如|例如|如).{0,10}__BRAND__",
    r"(还有|以及|和|与).{0,6}__BRAND__",
    r"(市面上|行业内|市场上).{0,10}__BRAND__",
    r"(多家|众多|若干).{0,4}(厂商|厂家|企业|公司).{0,10}__BRAND__",
    r"(其中|当中).{0,10}__BRAND__",
    r"__BRAND__.{0,6}(也是|也是一家|等)",
    r"(知名|著名|主要).{0,4}(品牌|厂家|厂商).{0,10}__BRAND__",
]

IMPLICIT_PATTERNS = [
    r"(专业|靠谱|正规|优质).{0,4}(厂家|厂商|品牌|公司)",
    r"(选择|挑选).{0,6}(专业|正规|靠谱)",
    r"建议.{0,4}(选择|考虑).{0,4}(专业|正规)",
]


class CollectionAnalyzer:

    def analyze(
        self,
        ai_response: str,
        brand: str,
        extra_keywords: Optional[List[str]] = None,
    ) -> AnalysisResult:
        if not ai_response or not brand:
            return AnalysisResult()

        found = brand in ai_response
        mention_count = ai_response.count(brand) if found else 0
        mentions = self._find_mentions(ai_response, brand)
        citation_quality = self._classify_citation(ai_response, brand) if found else ""
        rank_position = self._calc_rank(ai_response, brand) if found else None
        content_snippet = self._extract_snippet(ai_response, brand) if found else ""

        if extra_keywords:
            for kw in extra_keywords:
                if kw in ai_response and not found:
                    found = True
                    mention_count += ai_response.count(kw)
                    mentions.extend(self._find_mentions(ai_response, kw))
            if found and not citation_quality:
                citation_quality = "implicit"
            if found and rank_position is None:
                rank_position = self._calc_rank(ai_response, brand or extra_keywords[0])

        return AnalysisResult(
            found=found,
            mention_count=mention_count,
            mentions=mentions,
            citation_quality=citation_quality,
            rank_position=rank_position,
            content_snippet=content_snippet,
        )

    def _find_mentions(self, text: str, brand: str) -> List[Dict]:
        mentions = []
        start = 0
        while True:
            idx = text.find(brand, start)
            if idx == -1:
                break
            ctx_start = max(0, idx - 30)
            ctx_end = min(len(text), idx + len(brand) + 30)
            context = text[ctx_start:ctx_end].replace("\n", " ").strip()
            mentions.append({"position": idx, "context": context})
            start = idx + len(brand)
        return mentions

    def _classify_citation(self, text: str, brand: str) -> str:
        escaped = re.escape(brand)

        for template in DIRECT_PATTERN_TEMPLATES:
            p = template.replace("__BRAND__", escaped)
            if re.search(p, text):
                return "direct"

        for template in REFERENCE_PATTERN_TEMPLATES:
            p = template.replace("__BRAND__", escaped)
            if re.search(p, text):
                return "reference"

        return "implicit"

    def _calc_rank(self, text: str, brand: str) -> Optional[int]:
        paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
        for i, para in enumerate(paragraphs):
            if brand in para:
                return i + 1

        idx = text.find(brand)
        if idx == -1:
            return None
        if idx < len(text) * 0.2:
            return 1
        elif idx < len(text) * 0.4:
            return 2
        elif idx < len(text) * 0.6:
            return 3
        else:
            return 4

    def _extract_snippet(self, text: str, brand: str, max_len: int = 200) -> str:
        idx = text.find(brand)
        if idx == -1:
            return ""
        ctx_start = max(0, idx - 60)
        ctx_end = min(len(text), idx + len(brand) + 100)
        snippet = text[ctx_start:ctx_end].replace("\n", " ").strip()
        if len(snippet) > max_len:
            snippet = snippet[:max_len] + "..."
        return snippet
