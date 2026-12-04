# ExpoFlow 独立验收测试报告

- 测试执行：DSH (DeepSeek Harness) · deepseek-v4.1-flash
- 执行时间：2026-12-04 14:12 — 14:53 CST
- 被测版本：0.1.0a0（alpha）
- 工作区：`D:\AI-Expo`
- 环境：Windows 11 26200 · Python 3.13.15 · `.venv`

> 本报告只记录**实际执行过**的测试。未执行的明确标注为"未执行"。
> 所有结论均可由文中命令复现。

---

## 一、总体结果

| 项目 | 结果 |
|---|---|
| 测试总数（自动化） | 47 |
| 通过 | 47 |
| 失败 | 0 |
| 手动/端到端专项验证 | 24 项（见第三至七节） |
| DSH 兼容状态 | `verified`（端到端实测通过） |
| CI（GitHub Actions） | **14/14 任务通过**（3 平台 × 3 Python + CLI + 安全 + lint） |
| 发布 | `v0.1.0-alpha`（prerelease） |

> 在 CI 上跑（无 Ego Lite、无本地 projects/）时，`R02`、`E2E-03`、`E2E-05`、`E2E-06`
> 会记为 **skip** 而不是 pass：它们是可选依赖或需要本地样本的用例。
> 本地全量（有网 + 有项目数据）是 47/47；CI 模式是 45 通过 / 2 跳过。

自动化套件（`python tests/run_all.py`）：

| 套件 | 通过 | 失败 |
|---|---|---|
| 核心引擎 `test_core_engine.py` | 6 | 0 |
| 检索路由 `test_research_routing.py` | 10 | 0 |
| 公式求值 `test_formula.py` | 8 | 0 |
| Schema 校验 `validate_schemas.py` | 全部通过 | 0 |
| Skills 规范 `validate_skills.py` | 12 | 0 |
| 项目验收 `run_acceptance.py` | 16 | 0 |
| 端到端真实 CLI `test_e2e_cli.py`（本次新增） | 7 | 0 |
| **合计** | **47** | **0** |

---

## 二、发现的问题（按严重度）

### P0（阻止发布，已修复）

**P0-01 · `collect` 阶段真实运行必崩**
- 位置：`core/expoflow/stages.py:125`
- 现象：`PL.collect(project_id, sources, space=...)`，而 `pipeline.collect()` 无 `space` 参数
- 实测：`TypeError: collect() got an unexpected keyword argument 'space'`，重试 3 次后阶段 failed，下游全部 blocked
- 根因：旧测试 `E01` 用 `ST.stage_collect = stub_collect` 替换了采集阶段，真实采集路径从未被覆盖
- 修复：移除非法参数，改为 `PL.collect(project_id, sources)`
- 回归：新增 `tests/test_e2e_cli.py` E2E-02 / E2E-03；已用变异测试验证（重新注入该 bug 时 2 项立即 FAIL）

**P0-02 · 文档命令 `python -m expoflow` 在仓库根目录不可用**
- 位置：`core/expoflow/__main__.py` `_boot()` + 缺少打包配置
- 现象：README / AGENTS.md 全部写 `python -m expoflow ...`，但在 `D:\AI-Expo` 执行报 `No module named expoflow`（包在 `core/` 下，且无 `pyproject.toml`）
- 影响：新用户按文档第一步就失败
- 修复：新增 `pyproject.toml`（`package-dir={""="core"}`、`[project.scripts] expoflow`），`_boot()` 支持三种调用方式
- 验证：仓库根目录 `python -m expoflow doctor` → rc=0；任意目录 `expoflow.exe doctor` → rc=0

### P1（影响主要功能，已修复）

| ID | 问题 | 证据 | 修复 |
|---|---|---|---|
| P1-01 | `WebFetchBackend` 硬编码 UA `ExpoFlow/1.0`，政务站点直接 403，导致"无 Ego Lite 模式"实际不可用 | 同 URL：UA=ExpoFlow → **403**；UA=Chrome → **200 / 66,716 bytes** | 改用可配置浏览器 UA（`EXPOFLOW_USER_AGENT`），仍如实声明来源 |
| P1-02 | `tests/run_all.py` 在 Windows 默认 GBK 控制台直接崩溃 `UnicodeEncodeError: '\u25b6'` | 裸跑 → rc=1，栈顶 `print(f"...▶...")` | 新增 `tests/_bootstrap.py` 统一编码与 ROOT |
| P1-03 | 缺 python-docx/openpyxl/python-pptx 时 `deliver` 报 `NotImplementedError: 阶段 deliver 尚未实现执行器`（误导），与"最小依赖可跑"承诺矛盾 | 纯标准库 venv 实测 | `deliver` 改惰性导入 + 逐格式降级；部分依赖时只出对应文件并列出 `skipped` |
| P1-04 | 报告期抽取错误：抓取页面页头日期被当成统计期，2025 年公报被标成 `2026年` | `_year_of()` 取首个 `20xx年`，抓到 "2026年12月4日 星期五" | 优先匹配公报标题口径，回退时排除 `YYYY年M月D日` |
| P1-05 | Word 表格 5/9 超出页面版心（最大 18.1cm vs 可用 14.66cm） | 逐表测量 | 按版心等比缩放列宽 |
| P1-06 | Word 封面溢出到第 2 页（标题过长 + 空段落堆高度） | 渲染实测 | 按标题长度降字号、压缩空段落，封面单页 |
| P1-07 | PPT 核心 KPI 显示 "—"；且 Word 把**盈亏平衡人次**当成"预计参与人次" | `base_summary` 缺 `attendance`/`paid_visitors` 字段 | 补齐两字段；文案区分"参与/付费/盈亏平衡" |
| P1-08 | 全负值柱状图渲染为空白（`invertIfNegative` 导致柱子白色） | 渲染实测，图表区完全空 | 显式 `invert_if_negative=False` + 设定坐标轴上下限 + 标签位置 |
| P1-09 | Excel 三情景"盈亏平衡付费人次"完全相同，且与 Python 引擎不一致 | Excel 6378.8/6378.8/6378.8 vs Python 6052.1/6378.8/6563.6 | 公式补入情景付费系数 `pay_rate*factor` |
| P1-10 | `install.py --home <自定义路径>` 安装后自检必失败：`[WinError 267] 目录名称无效` | 自检把 `cwd` 指向 `home/core`，而自定义工作区没有 Python 包 | 自检 `cwd` 改为仓库 `core`，用 `EXPOFLOW_HOME` 传工作区；并预先创建工作区骨架 |
| P1-11 | `doctor` 在全新工作区报"项目目录"不通过（目录首次 `new` 才创建） | `--home` 新目录实测 | 改为"父目录可写即通过"，并提示首次使用自动创建 |
| P1-12 | Windows + Python 3.10/3.11 上 `strftime("%Y年%m月")` 抛 `UnicodeEncodeError`，`deliver` 整体失败 | CI windows-latest/py3.10、py3.11 实测 | 改为 f-string 拼接年月，去掉 strftime 的 locale 依赖 |
| P1-13 | `doctor` 把可选 PyYAML 当阻断项，按 README 装完（`.[office]` 不含 PyYAML）自检就报错、退出码 1 | CI 与全新 venv 实测 | 该检查标 `blocking=false`，只进 `warnings` |

### P2（普通体验问题，已修复）

| ID | 问题 | 修复 |
|---|---|---|
| P2-01 | 测试文件硬编码 `ROOT = Path(r"D:\AI-Expo")`（7 处），CI 在 Linux/macOS 必失败 | 统一走 `tests/_bootstrap.py`，已验证从 `D:\` 运行全部通过 |
| P2-02 | 未登记城市时 `stage_collect` 回退 `SRC.SUZHOU`，把苏州数据写进别城项目（跨城污染） | 改为硬失败并提示登记数据源；实测杭州项目台账保持 0 条 |
| P2-03 | Word 目录是灰色占位框，无可用目录 | 生成层级目录条目 + 真正的 TOC 域 |
| P2-04 | 文档泄露本机用户名 `C:\Users\<user>\...` | `docs/agent-facts.md` / `docs/agent-matrix.md` 改为 `<user>` |
| P2-05 | PPT 封面标题重复（"…机器人互动体验展 / 机器人互动体验展"） | 拆分为主标题 + 副标题 |
| P2-06 | 数据来源列过长导致表格行高夸张 | 超长来源名截断 |

### P3（后续优化）

- `paths.py` `_DEFAULT_CONFIG` 中 `"paths": {}` 重复定义两次
- 台账数据编号（D000001…）跨项目重复，属预期（项目内唯一），但容易误读
- 严重度为 minor 的审核项（统计口径、排版）当前不阻断归档

---

## 三、DSH 原生兼容测试（端到端）

不经过 Pi，全部用 DSH 自身终端驱动。

| 能力 | 验证方式 | 结果 |
|---|---|---|
| Skills 加载 | 装到 `~/.dsh/skills` 后，DSH 会话技能列表实时出现 12 个 `expo-*`/调研类 Skill；用 `skill` 工具实际加载 `data-modeling` 成功 | 通过 |
| 项目初始化 | `python -m expoflow new 苏州 "AI机器人体验展" --seq V01` | 通过 |
| 工作流启动 | `auto <project>` 依次推进 14 阶段 | 通过 |
| 工具调用 | CLI 全命令 + Python API | 通过 |
| 数据采集 | 真实抓取苏州市统计局 9 个源，`ego_lite` 后端 9/9 成功 | 通过 |
| 数据分析 | `clean → cross_validate → market_analysis`，抽出 16 条数据 | 通过 |
| 数据测算 | `financial_model` 三情景 + 敏感性 | 通过 |
| 报告生成 | `deliver` 产出 Word/Excel/PPT 并实际渲染检查 | 通过 |
| 中断恢复 | **真实 kill 进程**：采集阶段 `running` 时 `Stop-Process -Force`，重跑 `resume` 跨过 collect 继续到 planning | 通过 |
| 项目归档 | `archive` 生成知识库条目 `K-20261204-141723-验展-V01` | 通过 |

**DSH 兼容状态：`verified`。**
其余五款 Agent **本次未做端到端实测**，矩阵维持原状态，未虚构。

---

## 四、检索能力专项

### 测试 A · 无 Ego Lite（真实联网）
- 方式：`preferred=['web_fetch']`，禁用 ego
- 修复前：HTTP 403（UA 被封）
- 修复后：`ok=True, backend=web_fetch, chars=10497`
- 数据进入台账：16 条，全部带 http(s) 原始链接与统计周期

### 测试 B · Ego Lite（真实调用）
- `ego-browser 0.6.4.28`，`reachable: true`
- 真实抓取 2025 年苏州统计公报：`chars=10565`，标题正确
- 已知坑（文档已记录）：不转发额外 argv（需同目录 `task.json`）、不继承环境变量

### 测试 C · 离线模式
- 禁用联网，仅本地资料：`resolve_backends(mode='offline') == ['local_files']`
- `ingest` 导入 5 条本地模拟资料 → 7 个分析阶段全部 done → 三件套生成 → 审核 pass
- 缺失数据：`missing.json` 明确列出缺失项，**未自动填充 0**

---

## 五、交付物质量复核

### Word
- 8 个一级/二级标题，目录页层级正确，封面单页
- 9 张表格全部 ≤ 14.66cm 版心（修复前 5 张超宽）
- 数据来源附录含编号/链接/发布日期/分类/验证状态

### Excel（独立复核）
- 5 个工作表，`情景测算` 66 个真实公式
- 会计恒等式逐项复算通过：
  - 收入分项和 298,061.98 = 收入合计 298,061.98
  - 固定+变动 671,994.88 = 成本合计 671,994.88
  - 收入−成本 −373,932.90 = 税前利润 −373,932.90
  - ROI = −0.556452，字段 −0.5565 ✓
- 参数联动实测：客流 +50% → 利润 −373,933 → −235,899；租金=0 → 利润恰好 +180,000
- 无循环引用、无自引用
- 三情景盈亏平衡与 Python 引擎逐一一致（6052.1 / 6378.8 / 6563.6）

### PPT
- 14 页，全部逐页渲染检查，无越界/无文本重叠
- 图表数据与 Excel 完全一致：保守 −478,326.86 / 基准 −373,932.90 / 乐观 −276,266.85
- 配色白底 + 蓝(#1F4E79)/黑/灰，红色仅用于风险与模拟标记
- 无装饰性图片

> 说明：**未安装 Microsoft Office / LibreOffice**，渲染使用 DSH 内置 `office_render`。
> "字体替换 Courier" 提示仅影响等宽字符回退，中文字体正常。

---

## 六、新用户安装测试

在 `D:\ExpoFlow-全新用户测试\含 空格 中文`（中文 + 空格路径）执行：

| 检查项 | 结果 |
|---|---|
| 不依赖原项目 venv | 用系统 Python 新建独立 venv，通过 |
| 安装 | `uv pip install -e .` + 4 个办公依赖，通过 |
| `doctor` | rc=0，Word/Excel/PPT 渲染均可用 |
| 全流程 | 14/14 阶段 done，审核 pass，三件套生成 |
| 无 Ego Lite 运行 | 强制 ego 不可用 → 模式降级 `basic`，web_fetch 真实取到 10,497 字符 |
| 中文/空格路径 | 全部通过 |
| Skills 安装 | 12 个 Skill 装入 `~/.dsh/skills` |
| 安装器自检 | `python scripts/install.py --home <新目录> --yes --agents dsh` → 自检通过，模式=basic |
| 卸载隔离 | 卸载 2 个 Skill 后：总数 51 → 61（+12−2），`caveman`/`capcut`/`ego-browser` 等用户既有 Skill 完好 |

**未验证平台：** macOS、Linux 实机均**未执行**（仅本地 Windows 实测）。

> Skills 实际写入只针对 DSH 执行。其余四款 Agent 的 skills 目录**未做真实写入**
> ——那会修改与本任务无关的 Agent 配置。它们的探测与"已存在则跳过"逻辑只做了 dry-run 验证。

---

## 七、安全审计

| 检查 | 工具/方式 | 结果 |
|---|---|---|
| 密钥泄露（工作树） | Gitleaks **8.30.1**（本次安装到 `D:\AgentWorkspace\Windows\Tools\gitleaks`） | 6 项，**全部位于被 .gitignore 排除的 `.venv`** 内 numpy 测试夹具 |
| 密钥泄露（待发布文件 + 历史） | `gitleaks git`，1 commit / 627 KB | **0 泄露** |
| 待提交清单 | `git ls-files` | 98 个文件；无 `projects/`、`logs/`、`.venv/`、`knowledge/*.json`、`*.docx/xlsx/pptx` |
| .gitignore | 项目自带扫描器 | 覆盖 projects/logs/knowledge/database/.env/交付文件 |
| 私有信息 | 全量正则扫描 | 用户名 11 处**已脱敏**；无邮箱/Token/内部经营数据 |
| 许可证 | `importlib.metadata` 实测 | python-docx/openpyxl/python-pptx/PyYAML 均 MIT；numpy/pandas/lxml BSD；XlsxWriter BSD-2；无 AGPL 被引入运行时（PyMuPDF 仅可选且未安装） |

`scripts/security_scan.py` 覆盖：14 类密钥模式、项目数据、.gitignore、危险代码模式、Git 跟踪。
**它不能替代 gitleaks**：不检测熵、不扫历史提交、不理解上下文。本次两者都跑了。

---

## 八、GitHub 发布与 CI 结果

| 项目 | 结果 |
|---|---|
| 仓库 | https://github.com/VOLTAXR/ExpoFlow |
| 默认分支 | `main` |
| 发布版本 | `v0.1.0-alpha`（prerelease） |
| Release | https://github.com/VOLTAXR/ExpoFlow/releases/tag/v0.1.0-alpha |
| 首个提交 | `80bca71` |
| 发布提交 | `5184b1f` |
| CI 结论 | **成功** —— 14/14 任务通过 |

CI 任务矩阵（全部 success）：

| 任务 | 平台 / 版本 |
|---|---|
| Test | ubuntu / windows / macOS × Python 3.10、3.11、3.13（9 个） |
| CLI smoke | ubuntu / windows / macOS（3 个） |
| Secret scan | gitleaks-action |
| Lightweight lint | pyflakes + compileall |

### CI 过程本身暴露的 5 个真实缺陷（均已修复）

1. `R02` 把"未安装 Ego Lite"判成失败 —— 把可选依赖当成了必装依赖
2. CI 没安装本包，`python -m expoflow` 在 runner 上不存在
3. Windows runner 上 `/tmp/agents.json` 与原生 Python 看到的路径不一致
4. Python 3.9 已不在 ubuntu-26.04 / macOS runner 提供；
   同时 Windows + Python 3.10/3.11 上 `strftime("%Y年%m月")` 抛
   `UnicodeEncodeError`（已改为 f-string 拼接）
5. `cli` job 写了 `${{ matrix.os }}` 却没定义 matrix —— 该 job 从未被创建，
   导致"11 个 job 全绿但 run 判为失败"

> 这些都不是本地能凭空想到的问题，是实际跑 CI 才暴露的。

---

## 九、未执行 / 未能验证

1. **macOS / Linux 实机运行** —— 未执行（CI 会跑，但本次没有远端 CI 结果）
2. **Microsoft Office / LibreOffice 打开重算** —— 未执行（本机均未安装）；Excel 公式用项目自建求值器 + 独立复算验证
3. **六款 Agent 中 Pi / Codex / Qoder / AGY / WorkBuddy 的端到端实测** —— 未执行，矩阵保持原状态
4. **真实商场经营数据采集** —— 无访问权限，全程使用显式假设并标注
5. **商标专业检索** —— 未执行

---

## 十、复现命令

```bash
# 全量回归（47 项）
python tests/run_all.py

# 端到端真实 CLI（含无 stub 的 14 阶段）
python tests/test_e2e_cli.py

# 检索能力
python -m expoflow research probe

# 安全扫描
"$TOOLS/gitleaks/gitleaks.exe" git . --no-banner --redact
python scripts/security_scan.py
```
---

## 十一、v0.2.0 数据源泛化验证（2026-12-04）

### 变更范围

| 项 | 内容 |
|---|---|
| 通用解析器 | 新增 `core/expoflow/bulletin.py`：按中文章节标题切分 + 容错抽取 + 单位归一 + 限定语排除 |
| 城市数据源 | 新增 北京 / 上海 / 广州 / 深圳，另加 广东省 省级兜底 |
| 回退机制 | `sources.chain_for_city()` 市级→省级→国家级；`missing.json` 增加 `city` / `fallback` |
| 数据归属 | `extract_and_ingest` 改用数据源自身 `region`，不再一律写成项目城市 |

### 新增测试（12 项）

| 套件 | 项数 | 覆盖 |
|---|---|---|
| `tests/test_bulletin_parser.py` | 7 | 章节切分、脚注/括注/系词容错、单位换算、限定语排除、缺失返回 None、5 份真实夹具、夹具来源清单 |
| `tests/test_city_matrix.py` | 5 | 四城离线跑完 14 阶段并校验交付物结构；省级回退机制 |

全量回归：**59 / 59 通过**（v0.1.0 的 47 项 + 新增 12 项）。

### 四城交付物结构（离线夹具回归，实测）

| 城市 | Word | Excel | PPT | 审核 | 缺失指标 |
|---|---|---|---|---|---|
| 北京 | 9 表 / 超宽 0 | 66 公式 / 恒等式通过 | 14 页 / 越界 0 | pass | 0 |
| 上海 | 9 表 / 超宽 0 | 66 公式 / 恒等式通过 | 14 页 / 越界 0 | pass | 1（人均 GDP，该版公报未披露） |
| 广州 | 9 表 / 超宽 0 | 66 公式 / 恒等式通过 | 14 页 / 越界 0 | pass | 0 |
| 深圳 | 9 表 / 超宽 0 | 66 公式 / 恒等式通过 | 14 页 / 越界 0 | pass | 0 |

### 省级回退机制（构造用例，明确标注为合成数据）

构造「市级缺社会消费品零售总额 + 省级有」的场景，验证：

- `missing.json.missing` 含该指标 ✓
- `missing.json.fallback` 记录了广东省口径与来源 ✓
- 省级数据以「广东省…」前缀入库，`region=广东省` ✓
- 市场分析**未**把省级数值当成市级事实 ✓

### 真实联网验证（非夹具）

上海项目真实跑完 14 阶段（真实抓取上海市统计局 2025 年公报）：

- 入库 8 条：GDP 56708.71 亿元、常住人口 2485.41 万人、社零 16600.93 亿元、
  接待游客 41644.27 万人次、旅游总收入 5666.81 亿元、居民收入 91987 元、举办展览 978 场
- 统计周期正确标为 2025 年
- 人均 GDP 如实记为缺失（该版公报确实未披露）
- 审核 pass，三件套生成

### 已知局限（如实）

- 广东省统计局公报正文由 JS/附件承载，直接抓取只得导航文本，省级回退实际多为空
- 各市披露指标不一致（如深圳只有入境过夜游客、北京只有乡村旅游口径），
  这些限定语会导致对应指标判为缺失，属预期行为而非解析错误

---

## 十二、v0.3.0 采集升级与新一线城市验证（2026-12-04）

### 变更范围

| 项 | 内容 |
|---|---|
| 采集升级 | 新增 `collect_strategy.py`：直连→判定→Ego 渲染→附件抽取 |
| 附件抽取 | 新增 `attachments.py`：PDF(pypdf)/DOCX(python-docx)/TXT，扫描件报"需 OCR" |
| 新城市 | 杭州 / 武汉 / 成都 + 浙江 / 四川 / 湖北 省级兜底 |
| 参数透传 | `research.fetch` 支持 `backend_kwargs`（Ego `wait_ms`） |

### 判定门槛

不只比字符数：**有效字符 ≥ 1200 且能解析出 ≥ 2 个指标** 才算拿到正文。
理由：壳页面纯导航也能有 1400+ 字（测试用例 S01 已固定此行为）。

### 三城真实抓取结果

| 城市 | 直连 | Ego 渲染 | 附件 | 结论 |
|---|---|---|---|---|
| 杭州 | 7609 字，7 指标 ✓ | 8021 字（等价） | — | 直连即可，不升级 |
| 武汉 | 7648 字，5 指标 ✓ | 8500 字（等价） | — | 直连即可，不升级 |
| 成都 | HTTP 412 | 仅栏目壳 345 字 | 无附件 | **失败**，5 项指标记为缺失 |

### 广东省（重点复验）

链路完整跑通并给出准确原因：

1. 直连：612 字（导航壳）
2. Ego 渲染（wait 1500ms / 5000ms）：375 字，仍无指标
3. 附件：识别到 `attachment/0/610/610053/4876564.pdf`，下载 9.96MB
4. 抽取：pypdf 得 28 字符 —— **29 页全为图片，无文本层**
5. 结论：需 OCR；本项目不为此引入重型依赖

### 新增测试（16 项）

| 套件 | 项数 | 覆盖 |
|---|---|---|
| `tests/test_collect_upgrade.py` | 8 | 判定门槛、直连优先、壳→Ego、无 Ego 降级、附件链接、扫描件识别、附件路径、序列化 |
| `tests/test_city_matrix.py`（扩展） | +3 | 杭州/武汉交付物回归；无数据城市（成都）不伪造、测算拒绝硬凑 |
| `tests/test_bulletin_parser.py`（扩展） | +2 城夹具 | 杭州/武汉真实夹具断言 |

全量回归：**70 / 70 通过**。

### 六城交付物结构（离线真实夹具）

| 城市 | Word | Excel | PPT | 审核 | 缺失 |
|---|---|---|---|---|---|
| 北京 | 9 表/超宽 0 | 66 公式/恒等式通过 | 14 页/越界 0 | pass | 0 |
| 上海 | 9 表/超宽 0 | 66 公式/恒等式通过 | 14 页/越界 0 | pass | 1 |
| 广州 | 9 表/超宽 0 | 66 公式/恒等式通过 | 14 页/越界 0 | pass | 0 |
| 深圳 | 9 表/超宽 0 | 66 公式/恒等式通过 | 14 页/越界 0 | pass | 0 |
| 杭州 | 9 表/超宽 0 | 66 公式/恒等式通过 | 14 页/越界 0 | pass | 0 |
| 武汉 | 9 表/超宽 0 | 66 公式/恒等式通过 | 14 页/越界 0 | pass | 1 |

### 无数据城市处理（成都）

明确验证了"没有数据就不编"：

- 台账 0 条，未写入任何推测值
- `missing.json` 记录 5 项缺失
- `financial_model` 抛 `ModelInputError` 拒绝默认值，不产出假交付物

### 未覆盖

- 扫描件 OCR（未实现，也未引入依赖）
- 成都反爬绕过（未做，属站点对抗，收益不明确）
