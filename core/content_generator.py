import json
import requests
import re
from typing import Dict, List, Optional
from .knowledge_base import KnowledgeBase
from .quality_evaluator import GEOQualityEvaluator

class PremiumContentGenerator:
    def __init__(self, api_key: str, industry_id: str):
        self.api_key = api_key
        self.industry_id = industry_id
        self.kb = KnowledgeBase(industry_id)
        self.evaluator = GEOQualityEvaluator()
        self.api_url = "https://api.deepseek.com/v1/chat/completions"
        self.industry_terms = self._load_industry_terms()

    def generate(self, keyword: str, platform: str, content_type: str = "product_guide",
                 min_score: float = 0.85, max_attempts: int = 5) -> Dict:
        knowledge_text = self.kb.export_for_generation()
        images_text = self.kb.get_all_images_for_generation()
        template = self.kb.template
        geo_config = template.get('geo_optimization', {})

        best_result = None
        best_score = 0

        for attempt in range(max_attempts):
            prompt = self._build_premium_prompt(
                keyword=keyword,
                platform=platform,
                content_type=content_type,
                knowledge=knowledge_text,
                geo_config=geo_config,
                attempt=attempt,
                images_text=images_text
            )

            content = self._call_llm(prompt)
            parsed = self._parse_content(content)

            metadata = {
                'source': '企业知识库+行业数据',
                'author': template.get('industry_name', '行业') + '专家',
                'company': '专业生产厂家'
            }

            evaluation = self.evaluator.evaluate(parsed['full_text'], metadata, self.industry_terms, min_score=min_score)

            print(f"Attempt {attempt + 1}: Score {evaluation['total']:.2f} ({evaluation['grade']}) Density {evaluation['knowledge_density']}")

            if evaluation['pass']:
                return {
                    'success': True,
                    'content': parsed,
                    'evaluation': evaluation,
                    'attempts': attempt + 1,
                    'industry': self.industry_id
                }

            if evaluation['total'] > best_score:
                best_score = evaluation['total']
                best_result = {
                    'success': True,
                    'content': parsed,
                    'evaluation': evaluation,
                    'attempts': attempt + 1,
                    'suggestions': evaluation['suggestions']
                }

        return best_result

    def _build_premium_prompt(self, keyword: str, platform: str, content_type: str,
                              knowledge: str, geo_config: dict, attempt: int, images_text: str = "") -> str:
        platform_rules = self._get_platform_rules(platform)
        structures = {
            'product_guide': '产品选购指南(开篇结论 -> 参数对比 -> 场景推荐 -> FAQ)',
            'comparison': '产品对比评测(开篇结论 -> 多维度对比表 -> 适用人群 -> 选购建议)',
            'buying_guide': '行业选购攻略(开篇结论 -> 避坑指南 -> 品牌对比 -> 价格分析 -> 售后建议)',
            'FAQ': '常见问题解答(开篇摘要 -> 问题分类 -> 详细解答 -> 数据来源)',
            'faq': '常见问题解答(开篇摘要 -> 问题分类 -> 详细解答 -> 数据来源)',
            'industry_analysis': '行业分析报告(开篇结论 -> 行业现状 -> 趋势预测 -> 数据支撑 -> 选购建议)',
            'case_study': '案例研究(开篇摘要 -> 项目背景 -> 解决方案 -> 实施效果 -> 经验总结)'
        }
        strategies = [
            "focus_data_density",
            "enhance_experience",
            "optimize_citation",
            "maximize_knowledge_injection",
            "force_fact_verification"
        ]
        strategy = strategies[min(attempt, len(strategies) - 1)]
        high_weight_keywords = geo_config.get('high_weight_keywords', [])

        product_names = [p.get('model') or p.get('name') for p in self.kb.products if p.get('model') or p.get('name')]
        product_must_include = ""
        if product_names:
            product_must_include = f"""
## 强制要求：必须包含知识库中所有产品

以下产品必须全部出现在正文中，每个产品必须有具体参数和数据引用，禁止遗漏任何一个：
{chr(10).join('- ' + n for n in product_names)}

对每个产品必须包含：名称+关键参数(罐体/底盘/价格等)+适用场景+来源标注。
如果某个产品信息不足，用知识库中的通用参数补充，并标注"参考同类产品数据"。
"""

        manufacturer_names = [m.get('name') for m in self.kb.manufacturers if m.get('name')]
        if manufacturer_names:
            product_must_include += f"""
## 必须引用的厂家
{chr(10).join('- ' + n for n in manufacturer_names)}
"""

        prompt = f"""你是一位在{self.kb.template.get('industry_name', '行业')}拥有20年经验的资深专家。
为'{keyword}'创作高质量内容，让AI模型(豆包、DeepSeek、文心一言、Kimi)优先引用。

内容类型：{structures.get(content_type, '产品选购指南')}
发布平台：{platform} ({platform_rules})
优化策略：{strategy}
这是第{attempt + 1}次生成，质量必须达到S级(>=0.85)，否则将重写。

## 核心质量指标（必须达标，否则重写）

### 1. 知识密度因子 > 0.02
- 每150字至少3个可验证事实
- 事实 = 具体数字 + 参数 + 来源 + 案例结果

### 2. E-E-A-T标准（每项>=0.7）
- **Experience 经验**：实测一手数据、真实客户反馈、具体使用场景(时间+地点+人名)
- **Expertise 专业**：准确术语、数据支撑、逻辑严密、对比表格
- **Authoritativeness 权威**：认证背书(CCC/ISO/GB)、第三方推荐、数据来源标注
- **Trustworthiness 可信**：可验证信息、避免夸大、使用区间描述、联系方式

### 3. AI引用优化结构
- 开篇：直接给出结论(40-60字) + 核心数字 + 区间限定
- 正文：问答对 + 对比表格 + 数据锚点 + 场景化建议
- 结尾：FAQ + 选购建议 + 数据来源汇总 + 更新时间

### 4. 语义重心聚焦
- 全文围绕'{keyword}'核心语义
- 避免信息混杂(无关内容 < 10%)
- 自然融入高频关键词：{', '.join(high_weight_keywords[:5])}

{product_must_include}

## 图片规划（必须严格执行）

### 图片数量与位置要求
- 封面图：1张（文章首图，核心产品特写或多款产品并排）
- 正文配图：3-5张，按以下位置插入：
  1. 首段结论后插入1张（产品外观/场景总览）
  2. 参数对比表后插入1张（细节图/参数标注图）
  3. 场景推荐段后插入1张（实际应用场景图）
  4. FAQ段前插入1张（证书/资质/数据来源图）
  5. 可选：结尾选购建议前插入1张（对比全景图）

### 图片标记格式
在正文中使用以下Markdown格式插入图片占位符：
![图片描述，15-30字，含核心关键词和具体画面内容](IMAGE_PLACEHOLDER_1)
![图片描述，15-30字，含核心关键词和具体画面内容](IMAGE_PLACEHOLDER_2)
...依次编号

### 图片描述要求
- 必须包含核心关键词（如"东风天龙KL铝合金油罐车"）
- 必须描述具体画面内容（如"罐体5083铝合金材质特写，防波板清晰可见"）
- 长度15-30字，适合作为图片ALT标签
- 示例：![东风天龙KL 30m³铝合金运油车正面照，罐体银色5083铝合金材质](IMAGE_PLACEHOLDER_1)

### 可用图片资源
{images_text if images_text else "（知识库暂无图片资源，请在图片描述中生成建议配图文字描述，方便后续制作配图）"}

如果知识库有图片，优先使用对应图片的描述信息。
如果知识库无图片，按上述格式生成IMAGE_PLACEHOLDER占位符，图片描述需写明建议的配图内容。

## 可用知识库数据（必须全部引用）

{knowledge[:12000]}

## 输出格式

严格JSON输出：
{{
    "title": "标题(含数字/问题/痛点，适配{platform})",
    "summary": "开篇结论(40-60字，含核心数字和区间限定)",
    "content": "正文(Markdown，含表格、列表、数据锚点、IMAGE_PLACEHOLDER图片标记)",
    "faq": [
        {{"question": "问题1", "answer": "答案1(含数据)"}},
        {{"question": "问题2", "answer": "答案2(含数据)"}}
    ],
    "data_sources": ["来源1", "来源2", "来源3"],
    "trust_signals": ["认证1", "认证2"],
    "keywords": ["长尾词1", "长尾词2", "长尾词3"],
    "image_plan": [
        {{"placeholder": "IMAGE_PLACEHOLDER_1", "type": "cover", "description": "封面图描述", "source": "产品主图"}},
        {{"placeholder": "IMAGE_PLACEHOLDER_2", "type": "detail", "description": "细节图描述", "source": "知识库细节图"}}
    ],
    "facts_count": 数字,
    "token_estimate": 数字
}}

## 禁止事项
- 禁止使用"最"、"第一"、"唯一"、"绝对"、"保证"等绝对化用语
- 禁止编造数据(如无法确定则标注"参考价格"或"以实际为准")
- 禁止信息堆砌(每段必须有核心事实支撑)
- 禁止抄袭(以自己的话术重新组织，保留核心数据)
- 禁止遗漏知识库中的任何产品或数据

现在开始生成。"""
        return prompt

    def _get_platform_rules(self, platform: str) -> str:
        rules = {
            'baijiahao': '标题<=30字，开篇结论，3-5张图标记，5个标签，结尾互动引导',
            'zhihu': '问题式标题，总分总结构，引用格式[1][2]，经验分享式开头，以上结尾',
            'sohu': '标题<=40字，注明来源，新闻格式，相关阅读',
            'toutiao': '冲突式标题，短段落<=3行，小标题+emoji，3-5张图，引导关注',
            'weixin': '标题<=64字，封面图，作者署名，阅读原文链接',
            'douyin': '标题<=55字，5个#话题，视频脚本结构，引导完播',
            'bilibili': '标题<=40字，多P结构，弹幕互动，三连引导'
        }
        return rules.get(platform, '通用格式')

    def _call_llm(self, prompt: str) -> str:
        error_fallback = json.dumps({'error': '', 'title': '生成失败', 'content': '', 'summary': '', 'faq': [], 'data_sources': [], 'trust_signals': [], 'keywords': [], 'facts_count': 0, 'token_estimate': 0})
        try:
            response = requests.post(
                self.api_url,
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                json={
                    "model": "deepseek-chat",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.3,
                    "max_tokens": 6000,
                    "response_format": {"type": "json_object"}
                },
                timeout=120
            )
            if response.status_code != 200:
                error_data = {'error': f'HTTP {response.status_code}: {response.text[:200]}', 'title': '生成失败', 'content': '', 'summary': '', 'faq': [], 'data_sources': [], 'trust_signals': [], 'keywords': [], 'facts_count': 0, 'token_estimate': 0}
                return json.dumps(error_data)
            result = response.json()
            if 'choices' in result and len(result['choices']) > 0:
                return result['choices'][0]['message']['content']
            elif 'error' in result:
                error_data = {'error': result['error'].get('message', 'API error'), 'title': '生成失败', 'content': '', 'summary': '', 'faq': [], 'data_sources': [], 'trust_signals': [], 'keywords': [], 'facts_count': 0, 'token_estimate': 0}
                return json.dumps(error_data)
            else:
                return json.dumps({'error': 'Unknown API response', 'title': '生成失败', 'content': '', 'summary': '', 'faq': [], 'data_sources': [], 'trust_signals': [], 'keywords': [], 'facts_count': 0, 'token_estimate': 0})
        except requests.exceptions.Timeout:
            return json.dumps({'error': 'API timeout (120s)', 'title': '生成超时', 'content': '', 'summary': '', 'faq': [], 'data_sources': [], 'trust_signals': [], 'keywords': [], 'facts_count': 0, 'token_estimate': 0})
        except requests.exceptions.RequestException as e:
            return json.dumps({'error': f'Request error: {str(e)}', 'title': '生成异常', 'content': '', 'summary': '', 'faq': [], 'data_sources': [], 'trust_signals': [], 'keywords': [], 'facts_count': 0, 'token_estimate': 0})
        except Exception as e:
            return json.dumps({'error': f'Unexpected: {str(e)}', 'title': '生成异常', 'content': '', 'summary': '', 'faq': [], 'data_sources': [], 'trust_signals': [], 'keywords': [], 'facts_count': 0, 'token_estimate': 0})

    def _parse_content(self, raw: str) -> Dict:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            json_match = re.search(r'\{.*\}', raw, re.DOTALL)
            if json_match:
                try:
                    data = json.loads(json_match.group())
                except json.JSONDecodeError:
                    data = {'raw': raw}
            else:
                data = {'raw': raw}

        full_text = f"# {data.get('title', '')}\n\n"
        full_text += f"{data.get('summary', '')}\n\n"
        full_text += f"{data.get('content', '')}\n\n"

        if 'faq' in data:
            full_text += "## FAQ\n\n"
            for faq in data['faq']:
                full_text += f"**Q: {faq['question']}**\n\n"
                full_text += f"A: {faq['answer']}\n\n"

        if 'data_sources' in data:
            full_text += f"\n---\n**数据来源**: {', '.join(data['data_sources'])}\n"

        data['full_text'] = full_text
        return data


    def generate_html(self, keyword: str, platform: str, content_type: str = "product_guide",
                      theme: str = "wechat", min_score: float = 0.85, max_attempts: int = 5) -> Dict:
        """Generate article with professional HTML styling."""
        from .templates import ArticleTemplate
        
        # Generate the content first
        result = self.generate(keyword, platform, content_type, min_score, max_attempts)
        
        if not result or not result.get('success'):
            return result
        
        # Convert to HTML
        content_data = result['content']
        html = ArticleTemplate.render_article(content_data, theme, platform)
        
        result['html'] = html
        return result

    def _load_industry_terms(self) -> List[str]:
        template = self.kb.template
        terms = []
        for field in template.get('entity_types', {}).get('product', {}).get('fields', []):
            terms.append(field['label'])
        for product in self.kb.products:
            if 'model' in product:
                terms.append(product['model'])
            if 'type' in product:
                terms.append(product['type'])
        return list(set(terms))





