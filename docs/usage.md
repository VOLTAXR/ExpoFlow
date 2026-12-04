# ExpoFlow 使用手册（详细）

README 只保留四步上手。命令参考、数据契约、配置项、跨平台说明都在本文件。

---

## 1. 命令行参考

| 命令 | 用途 |
|---|---|
| `expoflow doctor` | 环境与依赖自检（返回 JSON，`ok` 为总判定） |
| `expoflow capabilities` | 检索能力检测 |
| `expoflow new <城市> <商场> [--seq T01] [--real]` | 新建项目（默认模拟项目） |
| `expoflow list` | 列出项目 |
| `expoflow auto <项目> [--stages a,b] [--force]` | 跑全流程或指定阶段 |
| `expoflow resume <项目>` | 断点续跑 |
| `expoflow stage <阶段> <项目> [--force]` | 单阶段执行/重跑 |
| `expoflow status <项目>` | 阶段状态与人工闸门 |
| `expoflow approve <项目> --note "..."` | 通过人工闸门 |
| `expoflow reject <项目> --note "..."` | 驳回人工闸门 |
| `expoflow reset <阶段> <项目>` | 重置该阶段及下游 |
| `expoflow log <项目> -n 50` | 执行日志 |
| `expoflow collect <项目> [--url U] [--mode offline]` | 采集数据 |
| `expoflow ledger <项目>` | 查看数据台账 |
| `expoflow missing <项目> [--metrics a,b]` | 查看缺失指标 |
| `expoflow ingest <项目> --file data.json` | 导入本地资料（离线模式主入口） |
| `expoflow research probe` | 探测可用检索后端 |
| `expoflow research fetch <URL>` | 抓取单个 URL |
| `expoflow research offline` | 列出本地资料 |
| `expoflow agents detect` / `matrix` | Agent 探测 / 生成兼容矩阵 |
| `expoflow agents install --agent dsh` | 安装 Skills 到某 Agent |
| `expoflow agents uninstall --agent dsh --skills a,b` | 移除指定 Skills |
| `expoflow agents shared` | 安装到共享路径 `~/.agents/skills` |

全局参数：`--home <目录>` 指定工作区根目录。

---

## 2. 十四阶段工作流

```
init → prerequisites → collect → clean → cross_validate
                            ↓
        ┌───────────────────┼───────────────────┐
        ↓                   ↓                   ↓
market_analysis   competitor_analysis   audience_analysis
        ↓
financial_model → planning → human_confirm → deliver
                                                  ↓
                                          quality_audit → archive
```

- 中间三个分析阶段可以并行。
- `human_confirm` 是硬闸门：不 `approve` 就不会生成对外文件。
- `quality_audit` 不通过时返回返修阶段，不能归档。
- 依赖未满足时越级执行会被 `blocked`，不会静默跳过。

断点续跑示例：

```bash
expoflow status my-project     # 看 next 是哪个阶段
expoflow resume my-project     # 只跑未完成的阶段
```

---

## 3. 数据台账契约

每条数据必须满足：

```json
{
  "data_id": "D000001",
  "metric": "地区生产总值",
  "value": 27695.1,
  "unit": "亿元",
  "region": "苏州市",
  "period": "2025年",
  "source_name": "苏州市统计局-2025年国民经济和社会发展统计公报",
  "source_url": "https://tjj.suzhou.gov.cn/...",
  "publish_date": "2026-04-30",
  "collected_at": "2026-12-04",
  "caliber": "按当年价格计算，初步核算数",
  "category": "official_statistics",
  "verify_status": "official_confirmed"
}
```

- `source_url` 必须是 `http(s)://`，否则 **拒收**。
- 缺失值写 `null`，**不是** `0`。
- `category`：`official_statistics` / `enterprise_disclosure` / `third_party_research` / `user_provided` / `model_estimate` / `unverified`。
- `verify_status`：`unverified` / `single_source` / `cross_verified` / `official_confirmed` / `conflicted`。
- 去重按 `(metric, region, period, value, unit)` 内容指纹。
- 时效按指标类型判 `fresh` / `aging` / `stale` / `unknown`，判不出就是 `unknown`，不会默认 fresh。

> `period` 取的是**报告期**，不是抓取日期。系统优先从公报标题识别年份，
> 并跳过页面页头的「YYYY年M月D日」。

---

## 4. 检索后端与模式

| 后端 | 默认 | 是否需要额外安装 |
|---|---|---|
| 网页抓取（标准库） | ✅ 内置 | 否 |
| 本地资料 | ✅ 内置 | 否 |
| Ego Lite | 可选 | 用户自行安装 |
| Playwright | 可选 | `pip install playwright` |
| Crawl4AI | 可选 | `pip install crawl4ai` |
| Firecrawl | 可选 | 需 API Key，不自动调用 |
| Search MCP | 可选 | 用户自行配置 |
| Agent 原生搜索 | 由 Agent 提供 | — |

三种模式自动判定：

| 模式 | 条件 | 能力 |
|---|---|---|
| `offline` | 只有本地资料 | 读 PDF/Word/Excel/CSV/Markdown，可出报告 |
| `basic` | 有网页抓取能力 | HTTP 抓取公开页面 |
| `enhanced` | Ego Lite 可用 | 浏览器渲染、JS 页面、登录态 |

强制指定：

```bash
expoflow collect <项目> --mode offline
```

**Ego Lite 不是必需依赖。** 没有它，`basic` 模式覆盖多数公开数据采集；
需要 JS 渲染的站点才会失败，失败会自动降级并记录原因。

网页抓取默认使用浏览器 UA（可用 `EXPOFLOW_USER_AGENT` 覆盖）。
原因是不少政务站点会直接拒绝非浏览器 UA（实测苏州市统计局对 `ExpoFlow/1.0` 返回 403）。

---

## 5. 数据源与城市支持（v0.2.0）

内置数据源，URL 均经实际访问验证：

| 城市 | 数据源 ID | 层级 | 说明 |
|---|---|---|---|
| 苏州 | `suzhou-tjj-gongbao-2025` | city | 2025 年统计公报正文 |
| 北京 | `beijing-tjj-gongbao-2025` | city | 2025 年公报；未披露住宿餐饮增加值与全市旅游总量 |
| 上海 | `shanghai-tjj-gongbao-2025` | city | 2025 年公报；未直接披露人均地区生产总值 |
| 广州 | `guangzhou-tjj-gongbao-2025` | city | 2025 年公报；人均 GDP 以「元」计，解析器会换算为万元 |
| 深圳 | `shenzhen-tjj-gongbao-2025` | city | 2025 年公报 |
| 广东省 | `guangdong-tjj` | province | 广州/深圳的省级兜底；公报正文由 JS/附件承载，当前常无可解析指标 |
| 全国 | `stats-gov-national` | national | 国家级基线 |

### 采集链与回退

```
市级源 → 省级源（如有）→ 国家级源
```

- 回退数据入库时 `metric` 会带地区前缀（如「广东省地区生产总值」），`region` 记为上级地区，
  `notes` 明确写明「非本市市级披露值，不得作为市级事实引用」。
- **分析、测算、人群分析只取本级数据**，避免省级 GDP 被当成市级 GDP 建模。
- `missing.json` 结构：

```json
{
  "city": "上海",
  "expected": ["年末常住人口", "地区生产总值", "..."],
  "missing": ["人均地区生产总值"],
  "fallback": [
    {"metric": "人均地区生产总值", "fallback_region": "广东省",
     "fallback_value": 11.2, "note": "市级未披露，此为上级地区口径，仅作参考"}
  ]
}
```

### 公报解析规则

解析器在 `core/expoflow/bulletin.py`，按「一、综合」「五、国内贸易」等中文数字章节标题
切分正文，再在对应章节内抽取。支持：

- 指标名与数值之间的脚注 `[4]`、括注 `（初步核算数）`、系词 `为/达到/约`
- 单位自动归一（元↔万元、万亿↔亿）
- 限定语排除（「乡村休闲旅游接待游客」不算全市接待游客）
- 抽不到就返回 `None`，进 `missing.json`，绝不估一个值

新增城市时通常只需在 `sources.py` 登记数据源；措辞差异由解析器覆盖，
除非出现全新指标才需要扩展 `bulletin.METRICS`。

---

## 6. 商业模式参数

测算参数集中在项目 `project.json` 的 `model_overrides`：

```json
{
  "model_overrides": {
    "mall_daily_footfall": 28000,
    "ticket_price": 69,
    "event_days": 12,
    "weekend_days": 4
  }
}
```

改完重跑：

```bash
expoflow stage financial_model <项目> --force
```

**硬性输入缺失时模型直接报错**，不用默认值糊过去：
城市人口、城市 GDP、商场日均客流。

三情景系数（`config/expoflow.yaml` 可覆盖）：

| 情景 | 参与系数 | 付费系数 |
|---|---|---|
| 保守 | 0.75 | 0.80 |
| 基准 | 1.00 | 1.00 |
| 乐观 | 1.20 | 1.15 |

情景只作用于转化率，票价与成本保持一致，避免「乐观情景同时假设涨价降本」。

---

## 7. Skills

12 个 Skill，遵循 [Agent Skills 规范](https://agentskills.io/specification)：

| Skill | 职责 |
|---|---|
| `expo-manager` | 项目管理、状态、断点续跑、人工闸门 |
| `city-research` | 城市市场调研 |
| `mall-research` | 商场与商圈调研 |
| `robot-expo-research` | 机器人展会与竞品调研 |
| `audience-analysis` | 目标人群分析 |
| `data-modeling` | 商业测算与敏感性分析 |
| `expo-planning` | 展会内容策划 |
| `report-generator` | Word/Excel/PPT 生成 |
| `quality-audit` | 九项质量审核 |
| `project-review` | 项目复盘与经验沉淀 |
| `research-router` | 检索后端路由与降级 |
| `data-ledger` | 数据台账与来源追溯 |

Skills 不引用任何 Agent 专属工具名，只说「做什么」，具体调用由适配层完成。

---

## 8. 配置

```bash
cp .env.example .env
```

| 变量 | 说明 |
|---|---|
| `EXPOFLOW_HOME` | 工作区根目录（留空自动探测） |
| `EXPOFLOW_PROJECTS` | 项目数据目录（默认 `<home>/projects`） |
| `EXPOFLOW_CONFIG` | 指定配置文件 |
| `EXPOFLOW_WRITE_GUARD` | `0` 关闭工作区写入保护（不推荐） |
| `EXPOFLOW_USER_AGENT` | 网页抓取的 UA |
| `EXPOFLOW_FONT_CN` | 报告中文字体（留空按平台选） |

工作区配置：`config/expoflow.yaml`（示例见 `config/expoflow.example.yaml`）。

---

## 9. 跨平台

| 平台 | 中文字体 |
|---|---|
| Windows | Microsoft YaHei |
| macOS | PingFang SC |
| Linux | Noto Sans CJK SC |

Linux 生成中文 PDF 需 `apt install fonts-noto-cjk`。

**不硬编码盘符。** 通过 `EXPOFLOW_HOME` 或向上查找 `expoflow.config.json` 定位工作区。

Windows 控制台默认 GBK，直接跑输出含 `▶`/`✓` 的脚本会 `UnicodeEncodeError`。
本项目已内置处理（`tests/_bootstrap.py` 统一 UTF-8）；若你自建脚本，请设 `PYTHONUTF8=1`。

---

## 10. 测试

```bash
python tests/run_all.py            # 全量回归（47 项）
python tests/test_e2e_cli.py       # 端到端真实 CLI（含无 stub 的 14 阶段）
```

单独跑：

```bash
python tests/test_core_engine.py
python tests/test_research_routing.py
python tests/test_formula.py
python tests/validate_schemas.py
python tests/validate_skills.py
python tests/run_acceptance.py
```

离线/无网环境可设 `EXPOFLOW_E2E_NETWORK=0` 跳过联网用例。

---

## 11. 安全扫描

发布前建议两条都跑：

```bash
gitleaks git . --no-banner --redact      # 需要自行安装 gitleaks
python scripts/security_scan.py          # 项目自带的轻量扫描
```

自带扫描器覆盖 14 类密钥模式、项目数据、`.gitignore`、危险代码、Git 跟踪，
**但不做熵检测、不扫历史提交**，不能替代 gitleaks。

### 采集升级（v0.3.0）

外层采集不再是一次 HTTP 请求，而是按判据升级：

```
直连抓取 → 判定(≥1200 字符 且 ≥2 个指标) → Ego Lite 渲染 → PDF/DOCX 附件抽取 → 失败并给出原因链
```

- 没有 Ego Lite：跳过渲染步骤并记录原因，不抛错
- 没有 pypdf：PDF 附件标记"未安装 pypdf"，其它类型不受影响
- 扫描件 PDF：报告"扫描件无文本层，需 OCR"
- 每次尝试都写进  1-原始数据/collect_log.json 的 ttempts 字段，便于排查

```bash
# 也可以用 CLI 单测某条链路
python -c "
from expoflow import collect_strategy as CS
r = CS.fetch_with_escalation('<公报URL>')
print(r.to_dict())
"
```
