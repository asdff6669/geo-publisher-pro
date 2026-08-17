import json
import requests
from pathlib import Path
from config.settings import BASE_DIR, TEMPLATES_DIR, REGISTRY_PATH, get_llm_config


class TemplateGenerator:
    def __init__(self, api_key: str):
        self.api_key = api_key
        _cfg = get_llm_config()
        self.api_url = _cfg["api_url"]
        self.model = _cfg["model"]
        self.provider = _cfg["provider"]
        self.templates_dir = TEMPLATES_DIR

    def generate(self, industry_name: str, sample_products: list, description: str = "") -> dict:
        prompt = f"""你是知识库架构专家。为'{industry_name}'行业设计完整的GEO知识库模板。

行业描述：{description}

样品产品：
{json.dumps(sample_products, ensure_ascii=False, indent=2)}

输出JSON格式，结构如下：
{{
  "industry_id": "英文id小写下划线",
  "industry_name": "中文名称",
  "description": "行业描述",
  "entity_types": {{
    "product": {{
      "name": "产品",
      "fields": [
        {{"key": "field_name", "type": "string|number|range|percentage|array|year|boolean", "required": true/false, "label": "中文标签", "unit": "单位", "options": ["选项1", "选项2"]}}
      ]
    }},
    "manufacturer": {{
      "name": "厂家",
      "fields": [...]
    }}
  }},
  "market_data_schema": {{
    "field_name": {{"type": "type", "unit": "unit", "source_required": true/false}}
  }},
  "fact_verification_rules": {{
    "must_have_source": ["需要来源的字段"],
    "number_precision": {{"字段": "精度规则"}},
    "update_frequency": {{"字段": "daily|weekly|monthly|quarterly|yearly"}}
  }},
  "ai_prompt_templates": {{
    "product_description": "产品描述的prompt模板",
    "comparison_table": "对比表的prompt模板",
    "buying_guide": "选购指南的prompt模板"
  }},
  "geo_optimization": {{
    "high_weight_keywords": ["高频关键词1", "高频关键词2"],
    "content_structure": ["开篇结论", "参数对比", "场景推荐", "FAQ"],
    "trust_signals": ["认证1", "认证2", "数据支撑"]
  }}
}}

要求：
1. 字段覆盖全面，涵盖所有选购决策参数
2. 包含价格、产地、认证、售后、应用场景
3. 同时考虑B2B和B2C需求
4. 添加GEO优化专用字段(AI搜索偏好)
5. 支持的类型：string, number, range, percentage, array, year, boolean

仅输出严格JSON格式，不要其他内容。"""

        try:
            response = requests.post(
                self.api_url,
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                json={
                    "model": self.model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.2,
                    "max_tokens": 4000,
                    "response_format": {"type": "json_object"}
                },
                timeout=90
            )
            if response.status_code != 200:
                raise RuntimeError(f"API returned HTTP {response.status_code}: {response.text[:200]}")
            result = response.json()
            if 'error' in result:
                raise RuntimeError(f"API error: {result['error'].get('message', 'unknown')}")
            if 'choices' not in result or not result['choices']:
                raise RuntimeError("API returned no choices")
            template = json.loads(result['choices'][0]['message']['content'])
        except requests.exceptions.Timeout:
            raise RuntimeError("API request timed out (90s)")
        except requests.exceptions.RequestException as e:
            raise RuntimeError(f"API request failed: {str(e)}")
        except json.JSONDecodeError as e:
            raise RuntimeError(f"API returned invalid JSON: {str(e)}")

        self._validate_template(template)

        filename = f"{template['industry_id']}.json"
        filepath = self.templates_dir / filename
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(template, f, ensure_ascii=False, indent=2)

        self._register_industry(template)
        return template

    def _validate_template(self, template: dict):
        required = ['industry_id', 'industry_name', 'entity_types', 'market_data_schema', 'geo_optimization']
        for key in required:
            if key not in template:
                raise ValueError(f"Template missing required key: {key}")
        if 'product' not in template['entity_types']:
            raise ValueError("Template must include product entity")
        geo = template.get('geo_optimization', {})
        if 'high_weight_keywords' not in geo:
            raise ValueError("Missing high_weight_keywords in geo_optimization")
        if 'content_structure' not in geo:
            raise ValueError("Missing content_structure in geo_optimization")
        print(f"Template validated: {template['industry_name']}")

    def _register_industry(self, template: dict):
        registry_path = REGISTRY_PATH
        if registry_path.exists():
            with open(registry_path, 'r', encoding='utf-8') as f:
                registry = json.load(f)
        else:
            registry = {"registry": [], "version": "1.0.0"}

        existing = [r for r in registry['registry'] if r['id'] == template['industry_id']]
        if existing:
            existing[0].update({
                "name": template['industry_name'],
                "description": template.get('description', ''),
                "template_file": f"{template['industry_id']}.json",
                "status": "active"
            })
        else:
            registry['registry'].append({
                "id": template['industry_id'],
                "name": template['industry_name'],
                "description": template.get('description', ''),
                "template_file": f"{template['industry_id']}.json",
                "status": "active"
            })

        with open(registry_path, 'w', encoding='utf-8') as f:
            json.dump(registry, f, ensure_ascii=False, indent=2)
        print(f"Industry registered: {template['industry_name']}")




