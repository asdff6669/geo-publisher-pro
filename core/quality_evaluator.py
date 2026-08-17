import re
import json
import logging
from typing import Dict, List

logger = logging.getLogger(__name__)


class GEOQualityEvaluator:
    def __init__(self):
        self.weights = {
            'experience': 0.25,
            'expertise': 0.25,
            'authoritativeness': 0.25,
            'trustworthiness': 0.25
        }
        self.experience_markers = [
            'measured', 'actual use', 'customer feedback', 'field test', 'we found',
            'based on experience', 'years of practice', 'real case', 'user feedback', 'personal experience',
            'field survey', 'factory test', 'user follow-up', 'installation site', 'after three years of use',
            '实测', '实际使用', '客户反馈', '现场测试', '我们发现', '用户反馈', '实地调研',
            '工厂测试', '用户回访', '安装现场', '三年使用', '师傅反馈', '实测数据', '亲测',
            '使用经验', '案例', '真实案例', '反馈', '体验'
        ]
        self.technical_terms = []
        self.authority_signals = [
            'ISO9001', 'CE certification', 'national patent', 'high-tech enterprise', 'industry standard',
            'quality inspection report', 'third-party testing', 'industry association', 'national certification', 'EU standard',
            'ISO', 'CE认证', '国家专利', '高新技术企业', '行业标准', '质量检测报告', '第三方检测',
            '行业协会', '国家标准', '欧盟标准', 'CCC认证', 'GB', 'JT/T', '认证', '资质'
        ]
        self.trust_signals = [
            'specific parameters', 'measured data', 'source', 'according to', 'data shows',
            'research shows', 'statistics', 'report', 'certification', 'warranty',
            '具体参数', '实测数据', '数据来源', '根据', '数据显示', '研究表明', '统计', '报告',
            '认证', '质保', '参考价格', '以实际为准', '仅供参考', '万', '元'
        ]
        self.hype_words = [
            'most', 'first', 'only', 'absolute', 'guarantee', '100%',
            'miracle', 'special effect', 'immediate results', 'invalid refund', 'radical cure'
        ]

    def evaluate(self, content: str, metadata: Dict, industry_terms: List[str] = None, min_score: float = 0.5) -> Dict:
        effective_terms = industry_terms if industry_terms else self.technical_terms

        scores = {
            'experience': self._score_experience(content),
            'expertise': self._score_expertise(content, effective_terms),
            'authoritativeness': self._score_authoritativeness(content, metadata),
            'trustworthiness': self._score_trustworthiness(content)
        }

        total = sum(scores[k] * self.weights[k] for k in scores)

        sorted_dims = sorted(scores.items(), key=lambda kv: kv[1])
        weak_dims = [name for name, _ in sorted_dims[:3]]
        reason = "低分维度: " + ", ".join(f"{n}({round(scores[n], 4)})" for n in weak_dims) if weak_dims else ""

        return {
            'scores': scores,
            'total': round(total, 4),
            'grade': self._grade(total),
            'knowledge_density': self._calc_knowledge_density(content),
            'suggestions': self._generate_suggestions(scores, content, effective_terms),
            'weak_dimensions': weak_dims,
            'reason': reason,
            'pass': total >= min_score
        }

    def _score_experience(self, content: str) -> float:
        score = 0.0
        marker_hits = sum(1 for m in self.experience_markers if m in content.lower())
        score += min(marker_hits * 0.04, 0.4)
        specific_params = re.findall(r'\d+\.?\d*\s*(kg|L|kW|mm|元|小时|天|吨|马力|目|mg/g)', content.lower())
        score += min(len(specific_params) * 0.03, 0.25)
        details = re.findall(r'(20\d{2}|河南|郑州|巩义|福建|龙岩|客户|工程师|师傅)', content)
        score += min(min(len(details), 5) * 0.04, 0.2)
        case_result_words = ('结果', '效果', '提升', '降低', '下降', '改善', '达标', '合格率')
        if ('case' in content.lower() and 'result' in content.lower()) or \
           ('案例' in content and any(w in content for w in case_result_words)):
            score += 0.15
        return min(score, 1.0)

    def _score_expertise(self, content: str, terms: List[str] = None) -> float:
        score = 0.3
        effective_terms = terms if terms else self.technical_terms
        if effective_terms:
            term_count = min(sum(1 for t in effective_terms if t in content), 3)  # 术语命中上限3次
            score += min(term_count * 0.05, 0.25)
        data_patterns = [
            r'根据.+?(统计|报告|研究|协会|学会).+?显示',
            r'数据来源',
            r'根据.+?(标准|规范|GB|ISO|ASTM)',
            r'\d+\.?\d*%',
            r'\d+\.?\d*\s*(元|万|亿)',
        ]
        # 每类数据模式命中上限3次，并按文本长度做密度归一化，防止"元/万"等堆砌刷分
        for pattern in data_patterns:
            hits = len(re.findall(pattern, content.lower()))
            if hits:
                density = min(hits, 3) / max(len(content), 1) * 1000
                score += min(density * 0.06, 0.06)
        logic_markers = ['首先', '其次', '因此', '综上', '值得注意的是', '对比来看', '从...角度来看']
        logic_count = sum(1 for m in logic_markers if m in content.lower())
        score += min(logic_count * 0.03, 0.15)
        if ' | ' in content and '---' in content:
            score += 0.1
        absolute_count = sum(1 for w in self.hype_words if w in content.lower())
        score -= absolute_count * 0.08
        return max(min(score, 1.0), 0.0)

    def _score_authoritativeness(self, content: str, metadata: Dict) -> float:
        score = 0.0
        if metadata.get('source'):
            score += 0.25
        if metadata.get('author') or metadata.get('company'):
            score += 0.15
        # 认证/资质命中每类最多计3次，并按文本长度做密度归一化
        cert_count = min(sum(1 for c in self.authority_signals if c in content), 3)
        cert_density = cert_count / max(len(content), 1) * 1000
        score += min(cert_density * 0.24, 0.3)
        third_party = ['专家推荐', '行业协会推荐', '用户满意度', '市场占有率', '品牌排行']
        tp_count = min(sum(1 for t in third_party if t in content.lower()), 3)
        score += min(tp_count * 0.08, 0.2)
        if re.search(r'20\d{2}', content):
            score += 0.1
        return min(score, 1.0)

    def _score_trustworthiness(self, content: str) -> float:
        score = 0.5
        numbers = re.findall(r'\d+\.?\d*', content)
        if len(numbers) >= 5:
            score += 0.15
        range_patterns = ['左右', '大约', '约', '参考价格', '具体以实际为准']
        range_count = min(sum(1 for r in range_patterns if r in content.lower()), 3)  # 命中上限3次
        score += min(range_count * 0.03, 0.1)
        if re.search(r'(电话|地址|网址|邮箱|微信)', content.lower()):
            score += 0.1
        if any(w in content.lower() for w in ['仅供参考', '实际效果因人而异', '以实物为准']):
            score += 0.05
        hype_count = sum(1 for h in self.hype_words if h in content.lower())
        score -= hype_count * 0.1
        vague_sources = ['据不完全统计', '相关数据显示', '研究显示', '数据显示']
        for vs in vague_sources:
            if vs in content.lower() and '(' not in content.split(vs)[0][-20:]:
                score -= 0.08
        return max(min(score, 1.0), 0.0)

    def _calc_knowledge_density(self, content: str) -> float:
        chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', content))
        english_words = len(re.findall(r'[a-zA-Z]+', content))
        total_tokens = chinese_chars + english_words
        facts = len(re.findall(r'\d+\.?\d*\s*[a-zA-Z\u4e00-\u9fff]+', content))
        facts += len(re.findall(r'(来源|数据来源|根据.+?显示)', content.lower()))
        density = facts / max(total_tokens, 1)
        return round(density, 4)

    def _grade(self, total: float) -> str:
        if total >= 0.95: return 'S+'
        if total >= 0.85: return 'S'
        if total >= 0.75: return 'A'
        if total >= 0.65: return 'B'
        if total >= 0.55: return 'C'
        return 'D'

    def _generate_suggestions(self, scores: Dict, content: str, terms: List[str] = None) -> List[str]:
        suggestions = []
        effective_terms = terms if terms else self.technical_terms
        if scores['experience'] < 0.6:
            suggestions.append('增加一手体验内容：具体使用场景、客户实测反馈、具体使用时间地点细节')
        if scores['expertise'] < 0.6:
            missing_terms = [t for t in effective_terms if t not in content]
            if missing_terms:
                suggestions.append(f'使用行业术语：{", ".join(missing_terms[:5])}')
            suggestions.append('添加行业数据、标准参考、对比表格')
        if scores['authoritativeness'] < 0.6:
            suggestions.append('加强权威性：添加认证(ISO/CE/专利)、第三方背书、数据来源标注')
        if scores['trustworthiness'] < 0.6:
            suggestions.append('提升可信度：添加具体参数、可验证信息(电话/地址)、避免绝对化用语')
            if any(h in content.lower() for h in self.hype_words):
                suggestions.append('去除绝对化用语：最、第一、唯一、保证等')
        density = self._calc_knowledge_density(content)
        if density < 0.02:
            suggestions.append(f'提升知识密度(当前{density}，目标>0.02)：每150字至少3个可验证事实')
        return suggestions
