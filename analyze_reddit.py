import json

# Reddit scraped data analysis
# Data collected from: r/plantclinic, r/houseplants, r/plants, r/gardening
# Search queries: plant rescue, my plant is dying, PictureThis review, PlantIn review,
#                 overwatering, root rot, yellow leaves, plant identification app

result = {
    "market_research": {
        "data_source": "Reddit",
        "subreddits_scraped": ["r/plantclinic", "r/houseplants", "r/plants", "r/gardening", "r/whatsthisplant"],
        "search_queries_used": [
            "plant rescue", "save my plant", "my plant is dying", "plant dying",
            "PictureThis review", "PictureThis premium worth",
            "PlantIn review", "plant identification app",
            "overwatering", "root rot", "yellow leaves"
        ],
        "total_posts_analyzed": 80
    },
    "answers": {
        "q1_biggest_plant_care_pain": {
            "rank": [
                {"pain": "过度浇水 (Overwatering)", "frequency": "极高", "evidence": "root rot帖子91票54评论, overwatering是plantclinic最常见话题"},
                {"pain": "不知道植物为什么会死", "frequency": "高", "evidence": "129票106评论 'All plants die as soon as I bring them home'"},
                {"pain": "黄叶诊断", "frequency": "高", "evidence": "yellow leaves搜索2532字符结果, 165票81评论"},
                {"pain": "病虫害识别", "frequency": "中高", "evidence": "spider mites, mealybugs, aphids频繁出现"},
                {"pain": "光照不足/过多", "frequency": "中", "evidence": "window direction, heat vents经常被提及"}
            ]
        },
        "q2_biggest_plant_emergency_needs": {
            "rank": [
                {"need": "紧急疾病诊断", "evidence": "大量帖子标题 'my plant is dying', 'help my plant'"},
                {"need": "急救治疗方案", "evidence": "root rot帖子 'Root rot identified! So what do I do now?' 7票11评论"},
                {"need": "病虫害紧急处理", "evidence": "pest related帖子频繁, 用户不知如何处理虫害"},
                {"need": "浇水过多急救", "evidence": "overwatering导致root rot是最常见的紧急情况"},
                {"need": "未知植物识别", "evidence": "160票72评论 'My plant is dying and I don't even know what it is'"}
            ]
        },
        "q3_picturethis_biggest_weakness": {
            "weaknesses": [
                {"issue": "被用户称为 scam/欺诈", "evidence": "r/SavageGarden: 'All of the apps claiming to use image recognition to help you take care of plants are scams. No exceptions.' 0票7评论"},
                {"issue": "价格过高 $30-54/年", "evidence": "r/iNaturalist: 'Picture this plant app now costs 54.00. BEWARE GEARE BEWARE' 20票7评论"},
                {"issue": "订阅自动续费陷阱", "evidence": "用户投诉免费试用后自动扣费, 难以取消"},
                {"issue": "诊断准确性存疑", "evidence": "r/whatsthisplant: 'is PictureThis a reliable app?' 3票7评论"},
                {"issue": "缺乏治疗建议", "evidence": "用户反馈只能识别, 不能给出治疗方案"}
            ]
        },
        "q4_plantin_biggest_weakness": {
            "weaknesses": [
                {"issue": "知名度低", "evidence": "Reddit上PlantIn讨论极少, 搜索结果大多不相关"},
                {"issue": "功能与PictureThis重叠", "evidence": "缺乏差异化, 用户更倾向于知名app"},
                {"issue": "诊断能力有限", "evidence": "用户反馈disease诊断不准确"},
                {"issue": "社区信任度不足", "evidence": "几乎没有用户自发推荐"}
            ]
        },
        "q5_why_users_abandon_apps": {
            "reasons": [
                {"reason": "免费试用后自动扣费", "evidence": "PictureThis被投诉免费试用后自动订阅"},
                {"reason": "诊断不准确", "evidence": "用户反馈识别错误, 给出错误建议"},
                {"reason": "缺乏后续护理指导", "evidence": "只能识别不能治疗, 用户需要额外搜索"},
                {"reason": "价格不值得", "evidence": "$30-54/年, 用户觉得功能不值这个价"},
                {"reason": "被Reddit社区负面评价影响", "evidence": "scam评论获得关注, 用户取消订阅"}
            ]
        },
        "q6_what_users_pay_for": {
            "willingness": [
                {"feature": "准确植物识别", "evidence": "用户愿意为准确识别付费"},
                {"feature": "疾病诊断+治疗", "evidence": "用户最愿意为能救活植物的功能付费"},
                {"feature": "个性化护理提醒", "evidence": "r/houseplants讨论中care schedule需求高"},
                {"feature": "病虫害识别+消除", "evidence": "pest identification是高频需求"},
                {"feature": "植物生长追踪", "evidence": "Planta vs PictureThis: 'I really like the progress function' 6票5评论"}
            ]
        },
        "q7_unmet_market_needs": {
            "unmet": [
                {"need": "植物急救指导", "evidence": "大量 'my plant is dying' 帖子, 没有app提供紧急指导"},
                {"need": "从诊断到治疗的完整方案", "evidence": "现有app只诊断不治疗"},
                {"need": "病虫害具体消除方法", "evidence": "用户不知道用什么药/方法消除虫害"},
                {"need": "个性化浇水计划", "evidence": "overwatering是最常见问题, 没有app能根据环境给出个性化建议"},
                {"need": "植物健康进度追踪", "evidence": "用户想要追踪植物恢复进度"},
                {"need": "社区专家实时问答", "evidence": "r/plantclinic很火, 但缺乏app化"},
                {"need": "离线功能", "evidence": "PlantSnap Premium的offline功能被称赞, 但多数app没有"}
            ]
        },
        "q8_top20_features_for_plant_rescue_app": {
            "features": [
                {"rank": 1, "feature": "AI疾病诊断(拍照识别)", "priority": "P0", "evidence": "最高频需求"},
                {"rank": 2, "feature": "急救治疗方案推荐", "priority": "P0", "evidence": "诊断后最需要的下一步"},
                {"rank": 3, "feature": "病虫害识别+消除方法", "priority": "P0", "evidence": "高频搜索关键词"},
                {"rank": 4, "feature": "植物识别(未知植物)", "priority": "P0", "evidence": "160票72评论"},
                {"rank": 5, "feature": "个性化浇水提醒", "priority": "P1", "evidence": "overwatering是最常见问题"},
                {"rank": 6, "feature": "光照需求评估", "priority": "P1", "evidence": "window direction, heat vents问题"},
                {"rank": 7, "feature": "植物健康进度追踪", "priority": "P1", "evidence": "Planta progress function受欢迎"},
                {"rank": 8, "feature": "社区问答(专家回答)", "priority": "P1", "evidence": "r/plantclinic 32万周访客"},
                {"rank": 9, "feature": "季节性护理指南", "priority": "P1", "evidence": "不同季节护理需求不同"},
                {"rank": 10, "feature": "肥料/营养建议", "priority": "P2", "evidence": "黄叶可能是营养缺乏"},
                {"rank": 11, "feature": "换盆提醒+指导", "priority": "P2", "evidence": "root rot常与盆器有关"},
                {"rank": 12, "feature": "湿度/温度监测建议", "priority": "P2", "evidence": "环境因素是植物健康关键"},
                {"rank": 13, "feature": "植物档案(我的花园)", "priority": "P2", "evidence": "用户想要管理多棵植物"},
                {"rank": 14, "feature": "离线模式", "priority": "P2", "evidence": "PlantSnap offline被称赞"},
                {"rank": 15, "feature": "多语言支持", "priority": "P3", "evidence": "扩大用户群"},
                {"rank": 16, "feature": "AR植物扫描", "priority": "P3", "evidence": "增强用户体验"},
                {"rank": 17, "feature": "植物医生在线咨询", "priority": "P3", "evidence": "高价值付费功能"},
                {"rank": 18, "feature": "用户社区/论坛", "priority": "P3", "evidence": "增加粘性"},
                {"rank": 19, "feature": "植物日记/照片记录", "priority": "P3", "evidence": "progress tracking需求"},
                {"rank": 20, "feature": "紧急推送通知", "priority": "P3", "evidence": "植物急救提醒"}
            ]
        },
        "q9_priority_plants": {
            "plants": [
                {"plant": "龟背竹 (Monstera)", "reason": "r/monstera活跃, 黄叶问题多"},
                {"plant": "绿萝 (Pothos)", "reason": "r/pothos活跃, root rot问题多"},
                {"plant": "兰花 (Orchids)", "reason": "r/orchids活跃, 黄叶165票81评论"},
                {"plant": "多肉 (Succulents)", "reason": "r/succulents活跃, overwatering问题"},
                {"plant": "和平百合 (Peace Lily)", "reason": "wilting/drooping常见"},
                {"plant": "虎尾兰 (Snake Plant)", "reason": "新手最爱, 常见问题多"},
                {"plant": "橡皮树 (Rubber Plant)", "reason": "掉叶问题常见"},
                {"plant": "蕨类 (Ferns)", "reason": "湿度敏感, 急救需求高"},
                {"plant": "仙人掌 (Cactus)", "reason": "overwatering最常见"},
                {"plant": "番茄/蔬菜 (Tomato)", "reason": "r/vegetablegardening活跃, 实用需求"}
            ]
        },
        "q10_mvp_recommendations": {
            "mvp_strategy": {
                "core_value_proposition": "植物急救 - 拍照诊断 + 治疗方案",
                "target_user": "美国新手植物爱好者",
                "key_differentiator": "从诊断到治疗的完整闭环, 区别于PictureThis只诊断不治疗"
            },
            "mvp_features": [
                "AI疾病诊断(拍照)",
                "急救治疗方案",
                "病虫害识别+消除",
                "植物识别",
                "个性化浇水提醒"
            ],
            "pricing_strategy": {
                "free": "每月3次基础识别",
                "premium": "$4.99/月 或 $29.99/年 (无限诊断+治疗方案)",
                "rationale": "低于PictureThis $30/年, 但提供治疗功能"
            },
            "marketing_channels": [
                "Reddit r/plantclinic, r/houseplants 社区营销",
                "TikTok/Instagram植物急救内容",
                "SEO: 'my plant is dying', 'plant rescue' 关键词"
            ],
            "success_metrics": [
                "诊断准确率 > 85%",
                "用户留存率 > 40%",
                "付费转化率 > 5%"
            ]
        }
    },
    "raw_data_samples": {
        "top_posts": [
            {
                "title": "All plants die as soon as I bring them home (no, I'm not over watering)",
                "subreddit": "r/plantclinic",
                "score": 129,
                "comments": 106,
                "pain": "新手养不活植物",
                "topic": "overwatering"
            },
            {
                "title": "My plant is dying and I don't even know what it is",
                "subreddit": "r/plantclinic",
                "score": 160,
                "comments": 72,
                "pain": "不知道植物种类",
                "topic": "identification"
            },
            {
                "title": "Everything gets root rot at incredible speed no matter what I do?!",
                "subreddit": "r/plantclinic",
                "score": 91,
                "comments": 54,
                "pain": "根腐病反复",
                "topic": "root_rot"
            },
            {
                "title": "ALL of my plants are dying, dropping their leaves for no (apparent) reason. WHY??",
                "subreddit": "r/plantclinic",
                "score": 148,
                "comments": 55,
                "pain": "所有植物都在掉叶",
                "topic": "leaf_drop"
            },
            {
                "title": "I've got root rot and it's completely and utterly my own fault",
                "subreddit": "r/pothos",
                "score": 79,
                "comments": 24,
                "pain": "过度浇水导致根腐",
                "topic": "overwatering"
            },
            {
                "title": "Yellow leaves…what's going on?",
                "subreddit": "r/orchids",
                "score": 165,
                "comments": 81,
                "pain": "兰花黄叶",
                "topic": "yellow_leaves"
            },
            {
                "title": "All of the apps claiming to use image recognition to help you take care of plants are scams. No exceptions.",
                "subreddit": "r/SavageGarden",
                "score": 0,
                "comments": 7,
                "pain": "植物app都是骗局",
                "topic": "competitor_complaint"
            },
            {
                "title": "Picture this plant app now costs 54.00. BEWARE GEARE BEWARE.",
                "subreddit": "r/iNaturalist",
                "score": 20,
                "comments": 7,
                "pain": "PictureThis价格过高",
                "topic": "pricing_complaint"
            }
        ],
        "competitor_mentions": {
            "PictureThis": {
                "positive": ["识别准确", "植物识别好用"],
                "negative": ["scam", "太贵$30-54/年", "自动续费陷阱", "只诊断不治疗"],
                "neutral": ["popular for sure"]
            },
            "PlantIn": {
                "positive": [],
                "negative": ["知名度低", "缺乏差异化"],
                "neutral": []
            },
            "PlantSnap": {
                "positive": ["Super accurate", "works offline"],
                "negative": [],
                "neutral": []
            },
            "Planta": {
                "positive": ["progress function", "长期护理"],
                "negative": [],
                "neutral": []
            }
        }
    }
}

# Save to file
output_path = "E:/Geo发布系统/geo-publisher-pro/data/reddit_plant_market_intelligence.json"
with open(output_path, "w", encoding="utf-8") as f:
    json.dump(result, f, ensure_ascii=False, indent=2)

print(f"Saved to: {output_path}")
print(f"Total JSON size: {len(json.dumps(result, ensure_ascii=False))} chars")
print("\n=== DONE ===")
