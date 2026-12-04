# 变更日志

格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [未发布]

## [0.3.0-alpha] - 2026-12-04

采集引擎增强 + 新一线城市扩展。

### 新增

**采集升级策略 `core/expoflow/collect_strategy.py`**
- 直连 → 判定 → Ego Lite 渲染 → PDF/DOCX 附件抽取，逐级升级
- 判定不只比字符数：要求"≥1200 有效字符 且 能解析出 ≥2 个指标"（壳页面纯导航也能上千字）
- 每一步都记录尝试结果与失败原因，最终失败时给出可读的原因链

**附件抽取 `core/expoflow/attachments.py`**
- 从页面识别 PDF/DOCX/DOC/TXT 附件链接，下载并抽纯文本，交给 bulletin 解析
- PDF 走 pypdf、DOCX 走 python-docx，都是可选依赖，缺失时标记原因不中断
- 扫描件（无文本层）明确报"需 OCR"，绝不返回伪造文本

**三个新一线城市**
- 杭州、武汉、成都统计局与 2025 年公报正文源（URL 均实际验证）
- 浙江、四川、湖北省级兜底源

**`research.fetch` 支持 `backend_kwargs`**
- 可向后端透传参数（如 Ego 的 `wait_ms`）；后端不接受时自动退回最小参数集

### 修复
- `research.fetch` 之前无法透传渲染等待参数，导致长页面拿不到正文

### 实测结论（如实）
- 杭州：直连 7609 字，7 个指标 ✓
- 武汉：直连 7648 字，5 个指标（人均 GDP 该版未披露）✓
- **成都：直连 HTTP 412；Ego 渲染仅栏目壳；无附件 → 采集失败，5 项指标全部记为缺失**，
  测算阶段明确拒绝用默认值硬凑
- **广东省公报：直连 612 字 → 渲染 375 字 → 附件为 29 页扫描件（无文本层）**，
  链路跑到最后并给出准确原因；要取数需 OCR，本项目不引入重型 OCR 依赖

### 测试
- 新增 `tests/test_collect_upgrade.py`（8 项）：判定门槛、直连优先、壳→Ego、无 Ego 降级、
  附件链接识别、附件抽取与扫描件识别、附件路径触发、结果可序列化
- `tests/test_city_matrix.py` 扩到 6 城 + 省级回退 + 无数据城市用例（8 项）
- 新增 杭州/武汉 真实公报夹具
- 全量：**70 项通过**

## [0.2.0-alpha] - 2026-12-04

数据源泛化：从「只支持苏州」扩展到五个核心会展城市，并把逐城市硬编码正则
换成通用的统计公报分段解析器。

### 新增

**通用公报解析器 core/expoflow/bulletin.py**
- 按「一、综合」「五、国内贸易」等中文数字章节标题切分正文，先定位章节再抽取
- 容错：允许指标名与数值之间出现脚注 `[4]`、括注 `（初步核算数）`、系词 `为/达到/约`
- 单位归一：元↔万元、万亿↔亿（广州「人均地区生产总值168279元」→ 16.8279 万元）
- 限定语排除：北京「乡村休闲旅游接待游客」不会被当成全市旅游指标
- 抽取不到一律返回 `None`，不做估计

**四个核心会展城市数据源**
- 新增 北京 / 上海 / 广州 / 深圳 统计局与 2025 年统计公报正文源（URL 均经实际访问验证）
- 新增 广东省统计局 作为省级兜底源

**省市国家级回退**
- `sources.chain_for_city()`：市级 → 省级 → 国家级
- 回退数据以「广东省xxx」形式入库、`region` 记为上级地区，`notes` 标注不得当作市级事实
- `missing.json` 新增 `city` 与 `fallback` 字段：市级缺失仍如实列出，回退候选单独记录
- 市场分析/测算/人群分析只取本级数据，避免省级 GDP 被当成市级 GDP 建模

### 修复
- `extract_and_ingest` 过去把所有数据写成项目城市，导致回退数据被误标为市级（口径污染）
- 苏州原有正则只覆盖「年末常住人口 N 万人」，无法处理北京脚注与广州括注写法

### 测试
- 新增 `tests/test_bulletin_parser.py`（7 项）：章节切分、容错、单位、排除、缺失、真实夹具
- 新增 `tests/test_city_matrix.py`（5 项）：四城离线跑完 14 阶段并校验
  Word 9 表无超宽 / Excel 66 公式且会计恒等式成立 / PPT 14 页无越界；外加省级回退机制用例
- 夹具为真实公报正文（`tests/fixtures/bulletins/`，含来源 URL 与 SHA256 清单）
- 全量：**59 项通过**


## [0.1.0-alpha] - 2026-12-04

首个公开 Alpha。版本号从内部 1.0.0 回退为 0.1.0-alpha：核心流程实测可用，
但只有 DSH 一款 Agent 做过端到端验证，其余五款仅完成适配。

### 新增
- `pyproject.toml` + `expoflow` 入口点：`pip install -e ".[office]"` 后可在任意目录执行 `expoflow`
- `tests/test_e2e_cli.py`：真实驱动 CLI 的端到端测试（不使用 stub 执行器）
- `tests/_bootstrap.py`：统一 ROOT 定位与 UTF-8 输出，测试不再硬编码盘符
- `adapters/agents/verification.json`：端到端实测记录，兼容矩阵状态由数据驱动
- `docs/usage.md`：命令参考、数据契约、配置、跨平台说明
- `docs/verification-report.md`：独立验收报告（测试项、结果、未执行项）
- `docs/assets/step{1,2,3}.png` + `scripts/terminal_shot.py`：图文教程配图（真实终端输出渲染）
- `scripts/fix_ledger_period.py`：把旧台账里错误的统计周期按原始文本修正（默认 dry-run）

### 修复
- `collect` 阶段真实运行必崩：`PL.collect(..., space=...)` 参数不存在（P0）
- `python -m expoflow` 在仓库根目录不可用，与文档不符（P0）
- 网页抓取硬编码 UA 被政务站点 403，导致无 Ego Lite 模式不可用（P1）
- `run_all.py` 在 Windows GBK 控制台抛 `UnicodeEncodeError`（P1）
- 缺可选渲染库时 `deliver` 误报"阶段尚未实现执行器"，且不降级（P1）
- 统计周期取成页面页头日期，2025 年公报被标成 2026 年（P1）
- Word 表格 9 张中 5 张超出版心宽度（P1）
- Word 封面溢出到第 2 页、目录为灰色占位框（P1/P2）
- PPT 核心 KPI 显示"—"，Word 把盈亏平衡人次当作预计参与人次（P1）
- PPT 全负值柱状图渲染为空白、类别标签与柱体重叠（P1）
- Excel 三情景盈亏平衡点相同且与 Python 引擎不一致（P1）
- 未登记城市时回退苏州数据源，造成跨城数据污染（P2）
- 文档泄露本机用户名（P2）
- 质量审核新增：表格超宽检查、标题层级跳级检查、Excel↔Python 交叉校验

### 已知限制
- 仅登记苏州与国家级数据源
- macOS / Linux 未实机验证
- 除 DSH 外五款 Agent 未做端到端实测

### 初始实现（首个可发布版本）

从 Pi 专属工作流升级为跨 Agent 开源工作流。

#### 新增

**核心架构**
- `core/expoflow/` 核心包，与 Agent 完全解耦
- 14 阶段工作流引擎：状态持久化、依赖校验、断点续跑、单阶段重跑、有限重试
- 人工确认闸门：未通过时硬性拒绝 `deliver` / `quality_audit` / `archive`
- 写入保护：默认只允许写工作区内
- 路径自动探测：不硬编码盘符，支持 `EXPOFLOW_HOME` 覆盖

**检索路由**
- `Research Router`：按优先级选择后端，失败自动降级并记录原因
- 六种后端：Agent 原生 / Ego Lite / Search MCP / Playwright / 网页抓取 / 本地资料
- 三种运行模式自动判定：offline / basic / enhanced
- 离线模式：读 PDF / Word / Excel / PPT / CSV / TXT / Markdown / JSON
- Ego Lite 降级为可选增强，缺失时系统照常运行

**数据层**
- 13 字段数据契约，缺来源链接直接拒收
- 内容指纹去重
- 时效自动判定（fresh / aging / stale / unknown）按指标类别配置阈值
- 交叉验证：多来源差异 >5% 标记 conflicted，不取平均
- 缺失指标显式记录，禁止填 0

**测算**
- 三情景（保守 / 基准 / 乐观）统一函数遍历，口径一致
- 完整测算链：客流 → 楼层 → 触达 → 参与 → 付费 → 收入/成本 → 利润/ROI/盈亏平衡
- 容量校验：展区容量利用率、机器人接待负荷率
- 单因子敏感性分析（±10% / ±20%）
- 会计恒等式校验与独立复算

**报告**
- Word：封面 / 目录域 / 执行摘要 / 数据来源 / 市场分析 / 人群分析 / 测算 / 策划 / 附录
- Excel：输入参数与公式分离，66 个真实公式，改参数自动重算
- PPT：咨询汇报风格，真实图表，红色仅用于风险
- 跨平台中文字体链（Windows / macOS / Linux）

**Skills**
- 12 个 Skill，遵循 Agent Skills 规范
- 10 个业务 Skill + 2 个支撑 Skill（research-router / data-ledger）
- 每个含输入、执行规范、输出、验收标准

**Agent 适配**
- 六款适配层：Pi / Codex / DSH / Qoder / AGY / WorkBuddy
- 真实探测安装路径、skills 目录、CLI 可用性
- 兼容矩阵生成，状态区分 5 档
- 安装/卸载 Skills，已存在的跳过

**工具**
- 统一 CLI：`python -m expoflow <command>`
- 交互式安装器：检测 Agent、按需装依赖、dry-run 预览
- Pi 11 个快捷命令（`/expo-*`）
- Excel 公式独立求值器（递归下降，不依赖 Excel/LibreOffice）

**文档**
- 中英文 README
- Agent 事实核查文档（区分已验证与待验证）
- 架构说明、第三方依赖清单
- CONTRIBUTING / SECURITY / CHANGELOG

**测试**
- 核心引擎端到端：6 项（含 14 阶段全流程真实跑通）
- 检索路由：10 项
- Skills 规范：12 项校验
- 项目验收：16 项
- GitHub Actions CI：多平台 + 敏感信息扫描

#### 变更

- 项目定位从 "Pi 专属工作流" 改为 "跨 Agent 开源工作流"
- 目录结构从 `scripts/*.py` 平铺改为 `core/expoflow/` 包结构
- 配置从单一 `project.yaml` 改为内置默认 + 配置文件覆盖
- 字体从硬编码 `Microsoft YaHei` 改为按平台动态选择

#### 修复

- 重试次数耗尽后无法再次执行同一阶段（改为每轮独立计数）
- `Ledger` 初始化时未落盘导致 `sources.json` 缺失
- 公式求值器无法处理嵌套括号与字符串字面量
- Markdown 表格误将 `import pipeline` 识别为 Pi 依赖
- 适配器探测时把用户已有 skills 目录误判为待创建目标

#### 已知限制

- 六款 Agent 均为 "仅完成适配"，未做端到端真实运行测试
- Qoder / AGY / WorkBuddy 的项目级配置机制未验证
- 各 Agent 的 MCP 配置格式未逐一验证
- 图片资料需外部 OCR，默认不支持
- Excel 公式求值器仅覆盖本项目使用的函数子集
- 无内置 LLM 调用，案情文本理解需由 Agent 侧完成

#### 安全

- `.gitignore` 排除真实项目数据、凭据、运行日志
- `.env.example` 不含任何真实密钥
- 提供 Gitleaks 扫描流程
- 明确记录非目标（非沙箱、非加密存储）
