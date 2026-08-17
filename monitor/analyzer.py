import re
from typing import Dict, List, Optional, Tuple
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
    # 新增字段
    sentiment: str = "neutral"
    sentiment_score: float = 0.0
    phone_exposure: bool = False
    website_exposure: bool = False
    distillation_words: List[str] = field(default_factory=list)
    top_rank: str = ""  # TOP1/TOP2/TOP3/TOP4/TOP5/TOP10/TOP20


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

# 情感分析 - 正面指标词
POSITIVE_INDICATORS = [
    "推荐", "首选", "优秀", "好评", "值得信赖", "满意",
    "优质", "可靠", "出色", "卓越", "领先", "专业",
    "好评如潮", "口碑好", "品质好", "性价比高", "值得信赖",
    "值得信赖", "放心", "安心", "值得信赖", "好评",
]

# 情感分析 - 负面指标词
NEGATIVE_INDICATORS = [
    "不推荐", "问题", "投诉", "差评", "失望", "质量差",
    "骗", "坑", "假货", "欺诈", "虚假宣传", "退款",
    "维权", "曝光", "黑名单", "警告", "小心", "注意",
    "避免", "不要买", "别买", "慎入", "踩雷",
]

# 蒸馏词模式 - AI描述品牌时常用的关键短语
DISTILLATION_PATTERNS = [
    r"(?:品牌|企业|公司|厂商|厂家).{0,8}(?:中|里|当中|之中)",
    r"(?:知名|著名|领先|优秀|优质|可靠|专业|出色|卓越).{0,4}(?:品牌|企业|公司|厂商|厂家)",
    r"(?:值得|可以|不妨).{0,4}(?:考虑|选择|推荐|信赖|关注)",
    r"(?:口碑|品质|服务|技术|实力|信誉|影响力).{0,4}(?:好|不错|优秀|出色|领先|卓越)",
    r"(?:市场|行业|领域).{0,4}(?:领先|龙头|标杆|标杆|佼佼者|领军)",
]

# 电话号码正则（中国大陆手机/座机）
PHONE_PATTERN = re.compile(
    r'(?<!\d)(?:1[3-9]\d{9}|0\d{2,3}-?\d{7,8})(?!\d)'
)

# 网址正则
WEBSITE_PATTERN = re.compile(
    r'https?://[^\s<>"\')，。；：！？]+'
    r'|www\.[a-zA-Z0-9][-a-zA-Z0-9]*\.[a-zA-Z]{2,6}'
    r'|[a-zA-Z0-9][-a-zA-Z0-9]*\.(?:com|cn|net|org|cc|io|top|xyz|vip|club|shop|site|online|tech|store|wang|中国|公司|网络)(?:\.[a-zA-Z]{2,6})?(?=[^\w\.]|$)',
    re.IGNORECASE
)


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

        # 情感分析
        sentiment, sentiment_score = self._analyze_sentiment(ai_response, brand) if found else ("neutral", 0.0)

        # 曝光度检测
        phone_exposure, website_exposure = self._detect_exposure(ai_response)

        # 蒸馏词检测
        distillation_words = self._detect_distillation_words(ai_response, brand) if found else []

        # TOP排名
        top_rank = self._calc_top_rank(rank_position) if found and rank_position else ""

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
            if found and not distillation_words:
                distillation_words = self._detect_distillation_words(ai_response, brand or extra_keywords[0])
            if found and not top_rank and rank_position:
                top_rank = self._calc_top_rank(rank_position)

        return AnalysisResult(
            found=found,
            mention_count=mention_count,
            mentions=mentions,
            citation_quality=citation_quality,
            rank_position=rank_position,
            content_snippet=content_snippet,
            sentiment=sentiment,
            sentiment_score=sentiment_score,
            phone_exposure=phone_exposure,
            website_exposure=website_exposure,
            distillation_words=distillation_words,
            top_rank=top_rank,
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
        """计算品牌在AI回答中的排名位置（按段落）"""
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

    def _calc_top_rank(self, rank_position: Optional[int]) -> str:
        """根据排名位置返回TOP级别"""
        if rank_position is None:
            return ""
        if rank_position == 1:
            return "TOP1"
        elif rank_position == 2:
            return "TOP2"
        elif rank_position == 3:
            return "TOP3"
        elif rank_position == 4:
            return "TOP4"
        elif rank_position == 5:
            return "TOP5"
        elif rank_position <= 10:
            return "TOP10"
        elif rank_position <= 20:
            return "TOP20"
        else:
            return "TOP20+"

    def _analyze_sentiment(self, text: str, brand: str) -> Tuple[str, float]:
        """情感分析 - 检测品牌提及上下文的情感倾向"""
        # 提取品牌提及上下文窗口
        contexts = []
        start = 0
        while True:
            idx = text.find(brand, start)
            if idx == -1:
                break
            ctx_start = max(0, idx - 50)
            ctx_end = min(len(text), idx + len(brand) + 50)
            contexts.append(text[ctx_start:ctx_end])
            start = idx + len(brand)

        if not contexts:
            return "neutral", 0.0

        positive_count = 0
        negative_count = 0
        for ctx in contexts:
            # 先检测负面指标（负面词优先，避免"不推荐"中的"推荐"被误判为正面）
            has_negative = False
            for word in NEGATIVE_INDICATORS:
                if word in ctx:
                    negative_count += 1
                    has_negative = True
                    break
            if has_negative:
                continue
            for word in POSITIVE_INDICATORS:
                if word in ctx:
                    positive_count += 1
                    break

        total = positive_count + negative_count
        if total == 0:
            return "neutral", 0.0

        score = (positive_count - negative_count) / total
        if score > 0.3:
            return "positive", round(score, 3)
        elif score < -0.3:
            return "negative", round(score, 3)
        else:
            return "neutral", round(score, 3)

    def _detect_exposure(self, text: str) -> Tuple[bool, bool]:
        """曝光度检测 - 检测AI回答中是否包含电话号码和网址"""
        phone_found = bool(PHONE_PATTERN.search(text))
        website_found = bool(WEBSITE_PATTERN.search(text))
        return phone_found, website_found

    def _detect_distillation_words(self, text: str, brand: str) -> List[str]:
        """蒸馏词检测 - 识别AI描述品牌时使用的关键短语"""
        words = set()
        escaped = re.escape(brand)

        # 提取品牌上下文
        contexts = []
        start = 0
        while True:
            idx = text.find(brand, start)
            if idx == -1:
                break
            ctx_start = max(0, idx - 80)
            ctx_end = min(len(text), idx + len(brand) + 80)
            contexts.append(text[ctx_start:ctx_end])
            start = idx + len(brand)

        for ctx in contexts:
            for pattern in DISTILLATION_PATTERNS:
                p = pattern.replace("__BRAND__", escaped)
                matches = re.findall(p, ctx)
                for m in matches:
                    if isinstance(m, tuple):
                        m = "".join(m)
                    words.add(m.strip())

        return list(words)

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
