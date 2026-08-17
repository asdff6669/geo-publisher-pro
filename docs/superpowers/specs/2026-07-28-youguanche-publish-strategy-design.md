# 油罐车（youguanche）每日发布与双 KPI 收录监测系统 设计

**作者**：Claude（Collaborator）
**日期**：2026-07-28
**项目根目录**：`E:\Geo发布系统\geo-publisher-pro\`
**Client ID**：`youguanche`
**目标**：在 30 天内，让油罐车类目每天产 3 ~ 5 篇博客园高质量文章，自动通知搜索引擎收录，监测 AI（DeepSeek + 豆包）是否在回答中引用并能展示访问量、UV、阅读来源。

---

## 1. 战略目标与可量化 KPI

| 维度 | KPI | 第 30 天目标 |
|---|---|---|
| **产量** | cnblogs 每日成功发布 3 ~ 5 篇 | 累计 ≥ 100 篇（30 × 3.5） |
| **质量** | E-E-A-T 评分 ≥ 0.80 才发 | 拦截率 < 15% |
| **收录** | 7 天内 Bing / Baidu 索引量 ≥ 80 篇 | 收录率 ≥ 70% |
| **AI 引用** | 监测关键词中 DeepSeek / 豆包提到品牌的次数 | 5 / 10 关键词成功 |
| **访问量** | 短链 UV 数（由 Cloudflare Workers 提供） | 累计 ≥ 30 UV |
| **来源可见** | 至少 60% UV 可定位 referrer / utm | referrer 命中率 ≥ 60% |

---

## 2. 范围（Scope）

**在范围内：**
- ✅ 油罐车类目（`youguanche`）的 cnblogs 发布流程改造
- ✅ 5 大工程模块（详见 §5）
- ✅ 监测 AI（DeepSeek + Doubao）与搜索引擎（Baidu + Bing）"收录"情况
- ✅ 短链接服务部署到 Cloudflare Workers（公网可访问）
- ✅ 轻量 web 仪表盘

**不在范围内（明确排除）：**
- ❌ 不修改 baijiahao / sohu / csdn 发布逻辑（用户要求"博客园先搞"）
- ❌ 不实现 huoxingtan（活性炭）的改造（保持现状）
- ❌ 不引入付费第三方分析（GA、Mixpanel 等）
- ❌ 不改写 AI 生成模型本身（保持 DeepSeek 调用）

---

## 3. 核心决策（已与用户确认）

| # | 决策 | 值 |
|---|---|---|
| 1 | 日产量 | 3 ~ 5 篇 / 天 |
| 2 | 质量阈值 | **E-E-A-T ≥ 0.80**（替代系统默认 0.85） |
| 3 | 重写上限 | 最多 5 次（不达标转 rejected drafts） |
| 4 | 主要平台 | **cnblogs only**（油罐车类目暂不投百家号/CSDN/搜狐） |
| 5 | 访问量追踪 | Cloudflare Workers 短链 UTM 跳转（302） |
| 6 | 短链域名 | Cloudflare `*.workers.dev`（先用免域名） |
| 7 | 收录监测 | DeepSeek + Doubao 引用 + Baidu + Bing site: 索引 |
| 8 | 监测频率 | 每天 1 次，自动后台调度 |
| 9 | 关键词组 | 10 个预置（见 §6.4） |
| 10 | 品牌识别 | `湖北随州同威专用汽车有限公司` + 4 别名 |
| 11 | 并发执行 | 5 个 worktree 并行（Window #1 ~ #5） |

---

## 4. 架构总览

```
                              用户页面
                                  │
                                  ▼
                        ┌──────────────────────┐
                        │ FastAPI app.py :8000 │
                        │  - /publish          │
                        │  - /drafts           │
                        │  - /dashboard (new)  │
                        │  - /monitor/...      │
                        └──────┬───────┬───────┘
                               │       │
                ┌──────────────┘       └──────────────┐
                ▼                                      ▼
        ┌──────────────────────┐           ┌─────────────────────┐
        │ core.content_generator│           │ monitor.scheduler    │
        │  - DeepSeek 调 API    │           │  - 每天 03:00 触发   │
        │  - 5 次重写上限       │           │  - 调度 search_index │
        │  - ≥ 0.80 才过线      │           │     + deepseek + doubao
        └────────┬─────────────┘           └────────┬───────────┬──┘
                 ▼ (生成 markdown)              ▼              ▼
        ┌──────────────────────┐         ┌──────────────┐ ┌──────────────┐
        │ publishers/cnblogs.py│         │ monitor/    │ │ monitor/    │
        │  - metaWeblog newPost│         │ collectors/ │ │ collectors/ │
        │  - 返回 permalink    │         │ search_index│ │ deepseek +  │
        └────────┬─────────────┘         │ (新)        │ │ doubao      │
                 ▼                       └──────┬──────┘ └──────┬──────┘
        ┌──────────────────────┐                ▼               ▼
        │ core/index_submit    │        ┌──────────────────────────────┐
        │ (新)                 │        │ monitor.db                   │
        │  - POST IndexNow     │        │  - monitor_tasks             │
        │  - 重试队列          │        │  - monitor_results           │
        └────────┬─────────────┘        │  - monitor_daily_stats       │
                 ▼                     └──────────────────────────────┘
        ┌──────────────────────┐
        │ 写 publish_records   │                ▲
        │ publish_records.json │                │
        └────────┬─────────────┘                │
                 ▼                              ▼
        ┌──────────────────────┐    ┌──────────────────────────────┐
        │ core/short_link.py   │───▶│ Cloudflare Workers           │
        │ (新)                 │    │  workers/link-relay/         │
        │  - create() 调远端   │    │  - GET /{short_id} → 302     │
        │  - 写本地 SQLite     │◀───│  - KV 计数                   │
        └──────────────────────┘    └──────────────────────────────┘
                                                │
                                                ▼
                                    ┌──────────────────────────────┐
                                    │ data/short_links.db          │
                                    │  - short_id / target / utm*  │
                                    │  - hit_count / timestamps    │
                                    └──────────────────────────────┘
                                                │
                                                ▼
                                    ┌──────────────────────────────┐
                                    │ web/templates/dashboard.html │
                                    │  - 5 个汇总数字              │
                                    │  - 文章列表 (pv / uv / 来源) │
                                    └──────────────────────────────┘
```

---

## 5. 五个并行窗口（Worktrees）

### Window #1 — 质量门槛与重写框架
**目标**：把生成分数阈值改 0.8，加 5 次重写上限，不达标稿件存档而非发布。

**改动文件**：
- `config/settings.py` — 把 `MIN_QUALITY_SCORE = 0.85` 改为 `0.80`，`MAX_GENERATION_ATTEMPTS` 改为 `5`
- `core/quality_evaluator.py` — 增加 `score = round(x, 4)` 输出精度控制
- `core/content_generator.py` — 加重试循环 (最多 5 次)，全部失败时抛 `QualityBelowThreshold` 异常
- `app.py` — 接 `QualityBelowThreshold` 异常 → status="below_quality" + score + reason
- `data/drafts/rejected/` — 失败稿件落到这里

**验收**：手动调生成器（threshold=0.95）→ 看到 ≤5 次重试 → 落 `rejected/` + API 返 below_quality。

---

### Window #2 — IndexNow 自动提交
**目标**：cnblogs 发布成功后立即提交给 Bing IndexNow，加速索引。

**改动文件**：
- `core/index_submit.py`（**新文件**）— 暴露 `submit_url(url)` 调 `https://api.indexnow.org/indexnow`，使用 Cloudflare Workers 的 host（`r.tongwei.workers.dev` 或最终绑定域）
- `publishers/cnblogs.py` — 在 `publish()` 返回 `status='published'` 之后调用 `submit_url(permalink)`
- `data/pending_index_queue.json` — 失败的 URL 进队列，下次启动重试
- `app.py` — `/publish` 接口在 records 写盘后跑一次 `submit_pending_queue()`

**验收**：发一篇 cnblogs → 30 秒内 hits IndexNow 接口 → 24h 内 Bing 索引可 site: 查询。

---

### Window #3 — Cloudflare Workers 短链 + 本地 SQLite 账本
**目标**：公网可访问的短链服务，每个短链自动 302 + UTM 透传 + KV 计数；本地账本同步。

**新文件**：
- `workers/link-relay/wrangler.toml` — Cloudflare Worker 项目配置
- `workers/link-relay/src/index.ts` — Worker 主逻辑（约 30 行 TypeScript）
  - `GET /:id` → 查 KV → 302 跳转 + 写 hit 日志 + increment
  - `POST /create`（Bearer Token 鉴权）→ body `target / utm_*` → 返 `short_id`
- `workers/link-relay/README.md` — 部署指南

**改动文件**：
- `core/short_link.py`（**新模块**）— 暴露 `create(target, utm_*)` → 调 Workers `/create` → 返 short_id → 写本地 SQLite
- `data/short_links.db`（**新 SQLite**）— 字段：`short_id / target_url / utm_source / utm_medium / utm_campaign / utm_content / client_id / created_at / hit_count / first_hit_at / last_hit_at / last_referrer`
- `.env` 加 `CF_WORKERS_BASE=r.tongwei.workers.dev`、`CF_WORKERS_TOKEN=...`（先写占位）

**验收**：本地 `short_link.create("https://cnblogs.com/svccs/p/21783342", utm_source="bing")` → 返 `https://r.tongwei.workers.dev/aB7K2` → 公网浏览器打开 → 302 到博客园 + Workers 仪表盘 +1 hit + 本地 SQLite hit_count=1。

---

### Window #4 — PV/UV 采集器 + AI 收录监测
**目标**：每天 1 次采集所有 youguanche 油罐车文章的两个数据维度：博客园 PV 与 AI 平台引用量。

**新文件**：
- `monitor/collectors/search_index.py`（新）— 自动查 `site:cnblogs.com/svccs` 在 Baidu / Bing 中的索引量；用 `requests` 抓搜索结果页解析 `<b>找到约 X 条结果</b>`，落到 `monitor_results`
- `monitor/collectors/blogcn_pv.py`（新）— 用 Playwright 打开 `cnblogs.com/svccs/p/{id}`，parse `<span id="post_view_count">XX</span>`，落到 `data/cnblogs_pv.json`
- `monitor/configs/youguanche_keywords.json`（新）— 10 个预置关键词 + 4 个品牌别名
- `monitor/configs/youguanche_task.json`（新）— 调度任务定义

**改动文件**：
- `monitor/scheduler.py` — 在 `_run_due_tasks()` 后增加对 `search_index` 与 `blogcn_pv` collector 的加载与执行
- `app.py` — 加 `POST /monitor/youguanche/setup` 一键创建初始 4 个 monitor_tasks（deepseek × doubao × baidu × bing）

**验收**：
1. 调 setup → 看到 monitor.db 里多 4 个 active 任务
2. 等 60 秒 → monitor_daily_stats 出现新行
3. 调 `GET /monitor/dashboard` → 看到 today.total_keywords > 0

---

### Window #5 — 轻量可视化仪表盘
**目标**：单页面表格汇总所有 youguanche 文章的（收录 / 阅读 / UV / 来源 / 跳转量）。

**新文件**：
- `web/templates/dashboard.html`（新）— 顶部 5 个数字卡片 + 文章列表表格
- `web/static/css/dash.css`（新）— 简洁表格样式（与 `monitor.css` 一致的配色）
- `web/static/js/dash.js`（新）— 拉 `/api/dashboard/youguanche` 数据 + 支持时间筛选

**改动文件**：
- `app.py` — 加 `GET /dashboard` 路由（HTML 模板）+ `GET /api/dashboard/youguanche`（JSON 接口）聚合四个数据源

**数据源**（4 个）：

| 数据源 | 拿到什么 |
|---|---|
| `data/records/publish_records.json` | 文章标题、URL、发布时间、平台 |
| `data/short_links.db` | 短链 + hits + referrer + utm |
| `data/cnblogs_pv.json` | 每篇博客园 PV |
| `monitor.db` (monitor_results + daily_stats) | 收录率、mention_count、citation_quality |

**验收**：浏览器打开 `http://localhost:8000/dashboard` → 看到 5 个卡片（总文章 / 累计 PV / 累计 UV / 收录率 / API 成本）+ 表格列出每篇文章的这几列。

---

## 6. 数据契约

### 6.1 publish_records.json 扩展字段
每条记录额外加：

```json
{
  "short_link": "https://r.tongwei.workers.dev/aB7K2",
  "indexnow_submitted_at": "2026-07-28T15:30:00",
  "indexnow_status": "queued|submitted|failed",
  "indexnow_response": "HTTP 200"
}
```

### 6.2 short_links.db schema

```sql
CREATE TABLE short_links (
  short_id        TEXT PRIMARY KEY,
  target_url      TEXT NOT NULL,
  utm_source      TEXT,
  utm_medium      TEXT,
  utm_campaign    TEXT,
  utm_content     TEXT,
  client_id       TEXT,                     -- e.g. 'youguanche'
  created_at      TEXT NOT NULL,            -- ISO 8601
  hit_count       INTEGER DEFAULT 0,
  first_hit_at    TEXT,
  last_hit_at     TEXT,
  last_referrer   TEXT
);
CREATE INDEX idx_client ON short_links(client_id);
```

### 6.3 cnblogs_pv.json

```json
{
  "last_run_at": "2026-07-29T03:05:00",
  "client_id": "youguanche",
  "articles": {
    "https://cnblogs.com/svccs/p/21783342": {
      "pv": 324,
      "comment_count": 5,
      "first_seen": "2026-07-22T15:38",
      "last_checked": "2026-07-29T03:05"
    }
  }
}
```

### 6.4 油罐车监测关键词组

```json
{
  "client_id": "youguanche",
  "brands": [
    "湖北随州同威专用汽车有限公司",
    "同威专用汽车",
    "同威罐车",
    "同威"
  ],
  "keywords": [
    "危险品油罐车厂家",
    "油罐车 选购指南",
    "铝合金罐车 碳钢罐车 区别",
    "油罐车 GB18564 标准",
    "湖北随州油罐车厂",
    "同威专用汽车",
    "加油车 半挂车 价格",
    "不锈钢化工液体运输车",
    "油罐车 CCC 认证",
    "食用油运输车 食品级不锈钢"
  ]
}
```

---

## 7. 错误处理

| 错误场景 | 处理 |
|---|---|
| 生成评分一直 < 0.80 | 第 5 次失败 → 落到 `data/drafts/rejected/` + 原因 + API 返 below_quality |
| cnblogs token 失效 | XML-RPC Fault → `_friendly_fault()` 识别 → 重试 1 次（提示"请到博客园刷新 MetaWeblog token"） |
| IndexNow 提交 429 / 5xx | 自动进 `pending_index_queue.json`，下次 app 启动重试，最多重试 3 次 |
| Cloudflare Worker 宕机 | create() 失败 → 退化为生成长 hash 短链写入本地，本地短链路由（仅自测） |
| Playwright 浏览器采集 PV 失败 | 单篇失败不阻塞全局，记录到 `data/collect_errors.log` |
| DeepSeek / 豆包 API 限流 | collector 自带 `rate_limit_per_hour=10` + 退避，下次整点重试 |

---

## 8. 测试计划

每个 Window 完工后跑：

| Window | 测试 |
|---|---|
| #1 | `pytest tests/test_quality_threshold.py -v`（手写 3 用例） |
| #2 | `python -m core.index_submit --test` 调 IndexNow 测试接口看 HTTP 200 |
| #3 | `python -m core.short_link --smoke` 创建→访问→查 SQLite |
| #4 | `python -m monitor.collectors.search_index --smoke` 跑一次看 monitor_results 有新行 |
| #5 | `curl http://localhost:8000/dashboard` 看 HTML 200 + JSON 字段齐全 |

---

## 9. 不在范围内但留作未来接入

- ❌ 百度主动推送 token（admin.baidu.com 后台拿，1 小时工作量）
- ❌ Google Indexing API（需 GCP Service Account JSON）
- ❌ Perplexity / 秘塔 / Kimi 监测 collector（collector 框架已就位，加 50 行即可）
- ❌ baijiahao / sohu / csdn publisher 也接入 IndexNow

---

## 10. 实施时间线（预估）

| 时间 | 动作 |
|---|---|
| T+0 | spec 用户审阅完成 |
| T+15min | 开 5 个 worktree，Window #1 ~ #5 并行跑 |
| T+1h | Window #1 + #2 完工（质量 + IndexNow） |
| T+2h | Window #3 Worker 代码完工（等部署 token） |
| T+2h | Window #4 collector 完工（需要 AppData/Local 已有浏览器） |
| T+3h | Window #5 仪表盘完工 |
| T+3.5h | 收尾：把 5 个 worktree 合回主分支 → 一次重启 8000 端口，跑 5 分钟端到端验证 |
