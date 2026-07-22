# -*- coding: utf-8 -*-
"""活性炭行业知识库全量填充：产品/厂家/市场数据/行业事实。"""
import json
import sys

import httpx

BASE = "http://localhost:8001"
IND = "activated_carbon"

# ============ 产品（5 个品类标杆，行业通用典型规格） ============
PRODUCTS = [
    {
        "name": "椰壳活性炭（饮用水深度处理型）",
        "raw_material": "椰壳",
        "form": "颗粒",
        "iodine_value": "≥1000 mg/g",
        "methylene_blue_value": "≥135 mg/g",
        "carbon_tetrachloride_adsorption": "≥60%",
        "hardness": "≥95%",
        "ash_content": "≤5%",
        "moisture": "≤10%",
        "particle_size": "6-12目 / 8-30目",
        "specific_surface_area": "≥1000 m²/g",
        "pore_volume": "0.45-0.55 cm³/g",
        "ph_value": "6-8",
        "price": "6500-12000元/吨",
        "packaging": "25kg/袋 或 500kg吨袋",
        "application": "饮用水深度处理、净水器滤芯、食品级提纯、医药精制",
        "certification": "涉水产品卫生许可批件、食品级检测报告",
        "origin": "海南/东南亚原料，福建/江苏加工",
        "brand": "行业通用",
        "stock": "常规备货",
        "lead_time": "3-7天",
        "after_sale_service": "提供当批次检测报告，指标不达标包退换",
        "test_report": "GB/T 12496 全项检测",
        "features": ["微孔发达，小分子吸附强，余氯去除率高，强度高反冲洗损耗低，适合饮用水场景"],
        "price_range": "6500-12000元/吨",
    },
    {
        "name": "煤质柱状活性炭（工业废气/VOC治理型）",
        "raw_material": "煤质",
        "form": "柱状",
        "iodine_value": "800-1000 mg/g",
        "methylene_blue_value": "≥120 mg/g",
        "carbon_tetrachloride_adsorption": "≥60-70%",
        "hardness": "≥90-95%",
        "ash_content": "≤15%",
        "moisture": "≤5%",
        "particle_size": "φ1.5/2.0/3.0/4.0mm",
        "specific_surface_area": "900-1100 m²/g",
        "pore_volume": "0.5-0.65 cm³/g",
        "ph_value": "7-9",
        "price": "4600-9500元/吨",
        "packaging": "25kg/袋 或 600kg吨袋",
        "application": "VOCs废气治理、油气回收、溶剂回收、脱硫脱硝、防毒面具",
        "certification": "第三方检测报告（GB/T 7702）",
        "origin": "山西/宁夏主产区",
        "brand": "行业通用",
        "stock": "常规备货",
        "lead_time": "5-10天",
        "after_sale_service": "支持小样穿透实验，提供再生处置建议",
        "test_report": "GB/T 7702 煤质颗粒活性炭检测",
        "features": ["四氯化碳吸附率高，中孔发达适合大分子VOC，机械强度高耐压差，可再生循环使用"],
        "price_range": "4600-9500元/吨（按碘值分级）",
    },
    {
        "name": "木质粉状活性炭（污水脱色/食品级）",
        "raw_material": "木质",
        "form": "粉状",
        "iodine_value": "900-1000 mg/g",
        "methylene_blue_value": "≥150-180 mg/g",
        "carbon_tetrachloride_adsorption": "-",
        "hardness": "-",
        "ash_content": "≤8%",
        "moisture": "≤10%",
        "particle_size": "200目通过率≥90%",
        "specific_surface_area": "950-1100 m²/g",
        "pore_volume": "0.55-0.7 cm³/g",
        "ph_value": "5-7",
        "price": "4500-8000元/吨",
        "packaging": "20kg/袋 内衬塑料袋",
        "application": "工业废水脱色除臭、糖类/味精/柠檬酸精制脱色、垃圾焚烧烟气二噁英吸附",
        "certification": "GB 29215 食品级（食品用途）",
        "origin": "福建/江西/浙江主产区",
        "brand": "行业通用",
        "stock": "常规备货",
        "lead_time": "3-7天",
        "after_sale_service": "提供脱色力实测数据，协助确定投加量",
        "test_report": "GB/T 12496 亚甲蓝/脱色力检测",
        "features": ["亚甲蓝值高脱色力强，中孔发达去大分子色素，投加灵活见效快，适合间歇式处理"],
        "price_range": "4500-8000元/吨",
    },
    {
        "name": "果壳活性炭（净水滤料型）",
        "raw_material": "果壳（杏壳/桃壳/核桃壳）",
        "form": "颗粒",
        "iodine_value": "≥900-1000 mg/g",
        "methylene_blue_value": "≥120 mg/g",
        "carbon_tetrachloride_adsorption": "≥55%",
        "hardness": "≥90%",
        "ash_content": "≤7%",
        "moisture": "≤10%",
        "particle_size": "8-24目 / 10-28目",
        "specific_surface_area": "900-1000 m²/g",
        "pore_volume": "0.45-0.55 cm³/g",
        "ph_value": "6-8",
        "price": "5000-9000元/吨",
        "packaging": "25kg/袋",
        "application": "自来水厂滤池、工业循环水净化、鱼缸/泳池水处理、贵金属提取",
        "certification": "涉水产品检测报告",
        "origin": "河北/山西果壳产区",
        "brand": "行业通用",
        "stock": "常规备货",
        "lead_time": "5-10天",
        "after_sale_service": "提供滤料装填方案建议",
        "test_report": "GB/T 12496 全项检测",
        "features": ["硬度适中耐磨耗，吸附与过滤双重功能，性价比介于椰壳与煤质之间"],
        "price_range": "5000-9000元/吨",
    },
    {
        "name": "蜂窝活性炭（VOC废气处理型）",
        "raw_material": "煤质/木质混合",
        "form": "蜂窝块状",
        "iodine_value": "≥650-800 mg/g",
        "methylene_blue_value": "-",
        "carbon_tetrachloride_adsorption": "苯吸附率≥35%",
        "hardness": "抗压强度≥0.8MPa",
        "ash_content": "≤12%",
        "moisture": "≤5%",
        "particle_size": "100×100×100mm / 100×100×50mm，孔径1.5-3mm",
        "specific_surface_area": "≥700 m²/g",
        "pore_volume": "0.4-0.5 cm³/g",
        "ph_value": "7-9",
        "price": "4000-7000元/立方米",
        "packaging": "纸箱包装，18块/箱",
        "application": "喷漆房/印刷/涂装废气处理、大风量低浓度VOC治理、油烟净化",
        "certification": "第三方吸附性能检测",
        "origin": "河南/河北主产区",
        "brand": "行业通用",
        "stock": "常规备货",
        "lead_time": "7-15天",
        "after_sale_service": "提供风量匹配计算与更换周期建议",
        "test_report": "苯吸附率/抗压强度检测",
        "features": ["风阻小适合大风量，床层压降低省电，更换方便，可搭配催化燃烧（CO）再生"],
        "price_range": "4000-7000元/立方米",
    },
]

# ============ 厂家（行业真实头部企业，供对比文参考） ============
MANUFACTURERS = [
    {
        "name": "福建元力活性炭股份有限公司",
        "location": "福建南平",
        "scale": "A股上市（300174），国内木质活性炭龙头",
        "annual_output": "10万吨级以上",
        "certification": "ISO9001、食品添加剂生产许可",
        "main_products": "木质活性炭、超级电容炭、药用炭、颗粒炭",
        "contact": "官网公开渠道",
        "website": "深交所公告/公司官网",
        "year_established": "1999年",
        "customer_case": "食品、医药、环保多行业头部客户",
        "after_sale_policy": "上市公司标准质保体系",
    },
    {
        "name": "宁夏华辉环保科技股份有限公司",
        "location": "宁夏石嘴山",
        "scale": "新三板挂牌，煤质活性炭规模企业",
        "annual_output": "数万吨级",
        "certification": "ISO9001",
        "main_products": "煤质柱状活性炭、压块破碎炭、酸洗炭",
        "contact": "官网公开渠道",
        "website": "公司官网",
        "year_established": "2003年前后",
        "customer_case": "水处理、空气净化工程客户",
        "after_sale_policy": "按合同质保",
    },
    {
        "name": "山西新华化工有限责任公司",
        "location": "山西太原",
        "scale": "国有大型活性炭与防护器材企业",
        "annual_output": "万吨级",
        "certification": "军工/民品双体系",
        "main_products": "煤质活性炭、防护器材用炭、催化剂载体炭",
        "contact": "官网公开渠道",
        "website": "公司官网",
        "year_established": "1950年代（老牌国企）",
        "customer_case": "军工、环保、化工领域",
        "after_sale_policy": "国企标准质保",
    },
    {
        "name": "福建省鑫森炭业股份有限公司",
        "location": "福建",
        "scale": "木质活性炭规模企业",
        "annual_output": "数万吨级",
        "certification": "ISO9001",
        "main_products": "木质颗粒炭、粉状炭、食品级活性炭",
        "contact": "官网公开渠道",
        "website": "公司官网",
        "year_established": "2000年代",
        "customer_case": "食品精制、水处理行业",
        "after_sale_policy": "按合同质保",
    },
    {
        "name": "福建省芝星炭业股份有限公司",
        "location": "福建",
        "scale": "木质活性炭专业生产商",
        "annual_output": "万吨级",
        "certification": "ISO9001",
        "main_products": "木质活性炭、椰壳炭加工",
        "contact": "官网公开渠道",
        "website": "公司官网",
        "year_established": "2000年代",
        "customer_case": "净水、食品行业",
        "after_sale_policy": "按合同质保",
    },
]

# ============ 市场数据（带来源） ============
MARKET_DATA = {
    "price_per_ton": "按品类与碘值分级：煤质柱状炭1400-9500元/吨（200-1000碘值，2025-06河南出厂价）；椰壳炭3000-12000元/吨（700-1100碘值）；木质粉状炭4500-8000元/吨；蜂窝炭4000-7000元/立方米 [来源：报告大厅/生意社2025年行情]",
    "market_size_china": "2023年中国活性炭市场规模约100亿元；预计2028年达136.1亿元 [来源：蝉魔方/共研咨询2025]",
    "output_volume": "2025年中国活性炭产量约111.9万吨，预计2028年达125.5万吨 [来源：共研咨询2025-10]",
    "demand_volume": "2025年中国活性炭需求量约85.3万吨，预计2028年达96.6万吨 [来源：共研咨询2025-10]",
    "global_market": "2024年全球活性炭市场规模84.5亿美元，预计2029年增至164.4亿美元 [来源：蝉魔方行业分析2025-03]",
    "iodine_value_range": "市售商品炭碘值普遍400-1100 mg/g，饮用水级≥1000，工业级600-900，低端填料级200-500",
    "supply_demand_note": "木质炭主产区：福建/江西/浙江（2023年木质炭产量98万吨，占全球30%）；煤质炭主产区：山西/宁夏 [来源：报告网2024-08]",
    "growth_drivers": "欧盟IED要求2025年VOCs减排40%带动工业废气炭需求年增15%；中国水污染防治行动推动市政水处理炭需求；全球PFAS治理推动GAC改造潮 [来源：共研咨询/Mordor Intelligence]",
}

# ============ 行业事实 ============
FACTS = {
    "国家标准": {
        "content": "GB/T 12496《木质活性炭试验方法》（含碘吸附值、亚甲蓝吸附值等分项）；GB/T 7702《煤质颗粒活性炭》系列；GB 29215《食品安全国家标准 食品添加剂 活性炭》；GB/T 13803《木质净水用活性炭》",
        "source": "全国标准信息公共服务平台",
        "updated": "2026-07-22",
    },
    "检测方法对照": {
        "content": "碘吸附值：GB/T 12496.8；亚甲蓝吸附值：GB/T 12496.10；强度：GB/T 12496.6；灰分：GB/T 12496.11（注意与ASTM D4607方法存在系统性偏差，跨标准数据不可直接对比）",
        "source": "GB/T 12496 分项标准",
        "updated": "2026-07-22",
    },
    "验收基线规则": {
        "content": "四项验收基线：碘值+亚甲蓝值+强度+灰分；要求供应商提供当批次检测报告而非型式检验报告；抽检与报告偏差>5%需复测；有条件时做小样穿透实验",
        "source": "行业通用验收实践",
        "updated": "2026-07-22",
    },
    "场景选型对照": {
        "content": "饮用水深度处理：椰壳炭碘值≥1000；工业废水预处理：碘值800-950；VOC废气：柱状/蜂窝炭看四氯化碳吸附率（≥60%）与苯吸附率（≥35%）；食品脱色：木质粉状炭亚甲蓝≥150",
        "source": "行业选型经验+指标国标",
        "updated": "2026-07-22",
    },
    "行业趋势": {
        "content": "双碳与VOCs政策驱动工业废气炭需求增长；椰壳炭因可持续属性增速领先（CAGR约6.8%）；再生活性炭与区域再生中心模式兴起；煤质炭仍占约43%份额主导成本敏感型市政招标",
        "source": "Mordor Intelligence 2026-01",
        "updated": "2026-07-22",
    },
    "常见掺假手段": {
        "content": "掺回收炭（灰分偏高、强度低）、虚标碘值（用低碘值炭充高碘值）、以煤质炭冒充椰壳炭（看比重与孔隙可鉴别）、检测报告用型检报告替代当批次报告",
        "source": "行业采购风险实践",
        "updated": "2026-07-22",
    },
}


def main():
    with httpx.Client(timeout=30) as c:
        r = c.post(f"{BASE}/auth/login", json={"username": "admin", "password": "GeohWqB47hWSP!"})
        assert r.status_code == 200, f"login failed: {r.text}"

        ok = {"product": 0, "manufacturer": 0, "market": 0, "fact": 0}
        for p in PRODUCTS:
            r = c.post(f"{BASE}/knowledge/add_product", json={"industry_id": IND, "product": p})
            ok["product"] += bool(r.json().get("success"))
        for m in MANUFACTURERS:
            r = c.post(f"{BASE}/knowledge/add_manufacturer", json={"industry_id": IND, "manufacturer": m})
            ok["manufacturer"] += bool(r.json().get("success"))
        for k, v in MARKET_DATA.items():
            r = c.post(f"{BASE}/knowledge/add_market_data", json={"industry_id": IND, "key": k, "value": v})
            ok["market"] += bool(r.json().get("success"))
        for cat, data in FACTS.items():
            r = c.post(f"{BASE}/knowledge/add_fact", json={"industry_id": IND, "category": cat, "data": data})
            ok["fact"] += bool(r.json().get("success"))

        print("写入成功:", json.dumps(ok))

        for ep, name in [("products", "产品"), ("manufacturers", "厂家"), ("market_data", "市场数据"), ("facts", "行业事实")]:
            r = c.get(f"{BASE}/knowledge/{IND}/{ep}")
            d = r.json()
            n = len(d) if isinstance(d, (list, dict)) else d
            print(f"验证 {name}: {n} 条")


if __name__ == "__main__":
    main()
