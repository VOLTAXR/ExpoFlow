# ExpoFlow

**跨 Agent 的机器人展会策划工作流 · 一套 Python 核心，六款 Agent 都能驱动**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Status](https://img.shields.io/badge/status-alpha-orange.svg)](CHANGELOG.md)

中文 | [English](README.md)

> **当前是 Alpha（v0.3.0-alpha）。** 核心流程已实测可用，六款 Agent 中只有 DSH 做过端到端实测。
> 未实测的差异在下面的兼容矩阵里如实标注，不打包票。

---

## 一分钟看懂

你给一个城市和一个商场，ExpoFlow 按 14 个固定阶段把展会策划做完：

```
城市调研 → 商场商圈 → 竞品 → 人群 → 客流测算 → 策划 → 人工确认 → 出文件 → 审核 → 归档
```

产出三份可直接交付的文件：**Word 调研报告**、**Excel 测算模型**、**PPT 策划方案**。

它跟"让 AI 写一份 PPT"的区别是三条硬规则：

- 每条数据必须带 `http(s)` 原始链接，缺链接直接拒收
- 缺数据就留空写进 `missing.json`，**不填 0、不编数**
- 所有数值由 Python 算，Excel 里是 66 个真公式，改参数自动重算

---

## 四步上手

### 步骤 1 · 下载

```bash
git clone https://github.com/VOLTAXR/ExpoFlow.git
cd ExpoFlow
```

### 步骤 2 · 安装

```bash
# 建虚拟环境（不要用系统 Python 直接装）
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

# 安装核心 + Word/Excel/PPT 生成能力
pip install -e ".[office]"

# 把 12 个 Skill 装进你的 Agent（自动探测已装哪些）
python scripts/install.py --yes
```

![安装与启动](docs/assets/step1.png)

<sub>图 1：`install.py` 装 Skill，`doctor` 自检。① 装 Skill ② 完成 ③ 自检 ④ 通过</sub>

### 步骤 3 · 用一句话启动一个展会任务

把城市和商场换成你要的即可，下面是可直接复制的示例：

```bash
expoflow new 苏州 龙湖星湖天街 --seq T01
expoflow auto 苏州-龙湖星湖天街-T01
```

流程会跑到**人工确认**停下，这是设计如此（不经人确认不出对外文件）：

```bash
expoflow approve 苏州-龙湖星湖天街-T01 --note "确认策划方向与预算"
expoflow auto 苏州-龙湖星湖天街-T01 --stages human_confirm,deliver,quality_audit,archive
```

![输入需求与运行](docs/assets/step2.png)

<sub>图 2：① 建项目 ② 启动 ③ 在人工确认处停下 ④ 确认 ⑤ 14/14 完成</sub>

### 步骤 4 · 看成果

文件在 `projects/<项目ID>/07-交付文件/`：

| 文件 | 内容 |
|---|---|
| `...市场调研与分析报告.docx` | 城市与商场分析、人群、测算结论、数据来源附录 |
| `...商业测算模型.xlsx` | 输入参数 / 三情景 / 敏感性 / 数据来源，全公式 |
| `...策划方案.pptx` | 定位、亮点、展区、动线、情景对比、风险 |

![成果](docs/assets/step3.png)

<sub>图 3：① 目录位置 ② Word ③ Excel ④ PPT</sub>

> 截图来自真实终端输出，由 `scripts/terminal_shot.py` 渲染，不是设计稿。

---

## 六款 Agent 怎么装

Skills 就是一个含 `SKILL.md` 的目录，装到 Agent 的 skills 目录即可。

| Agent | 一条命令 | Skills 目录 | 实测状态 |
|---|---|---|---|
| **DSH** | `expoflow agents install --agent dsh` | `~/.dsh/skills/` | ✅ **verified** — 端到端跑通 14 阶段 |
| Pi (WSL) | `cp -r skills/* ~/.pi/agent/skills/` | `~/.pi/agent/skills/` | ⚪ adapted — 未端到端实测 |
| Codex | `expoflow agents install --agent codex` | `~/.codex/skills/` | ⚪ adapted — 未端到端实测 |
| Qoder | `expoflow agents install --agent qoder` | `~/.qoder/skills/` | ⚪ adapted — 未端到端实测 |
| AGY | `expoflow agents install --agent agy` | `~/.gemini/config/skills/` | ⚪ adapted — 未端到端实测 |
| WorkBuddy | `expoflow agents install --agent workbuddy` | `~/.workbuddy/skills/` | ⚪ adapted — 未端到端实测 |

**状态含义：**

- `verified` = 在该 Agent 内真实跑完整个流程（本次由 DSH 实测）
- `adapted` = 安装路径与 CLI 已确认，**但没做过端到端运行测试**

没实测就是没实测，不写成"支持"。如果你在其它 Agent 里跑通了，欢迎提 Issue 更新矩阵。

也可以装到共享路径 `~/.agents/skills/`，一次装多款共用：

```bash
expoflow agents shared
```

---

## Ego Lite 不是必装

Ego Lite 只是**可选**的浏览器渲染后端，用来抓需要 JS 渲染的页面。

- 不装它：`basic` 模式用标准库 HTTP 抓取，覆盖多数政务/媒体公开页
- 装了它：多出 JS 页面和登录态能力

```bash
expoflow research probe     # 看当前到底能用什么
```

三种模式自动判定，也可以强制：

| 模式 | 条件 |
|---|---|
| `offline` | 只有本地资料，完全不联网 |
| `basic` | 有网页抓取能力（默认，无需 Ego Lite） |
| `enhanced` | Ego Lite 可用 |

本项目不自动安装浏览器，也不自动调用任何付费服务。

---

## 它解决的问题

| 常见问题 | ExpoFlow 的做法 |
|---|---|
| 数字没来源，客户一问就哑 | 每条数据带原始链接，缺链接拒收 |
| 缺失数据被"估一个"填上 | 留空 + 写进 `missing.json`，不填 0 |
| 编造商场销售额/租金 | 硬性禁止，只能由商场书面提供 |
| 假设公司有某款机器人 | 无设备清单时只写能力需求，不写型号 |
| 让人工心算 ROI，算错还不自知 | 全部 Python 计算 + 独立复算校验 |
| 预测数字被当成历史经验 | 分类隔离，`model_estimate` 永不写入历史 |
| 策划做完才发现不可行 | 容量约束与盈亏平衡前置校验 |

---

## 文档

- [使用手册（命令、数据契约、配置、跨平台）](docs/usage.md)
- [独立验收报告（测试项与结果）](docs/verification-report.md)
- [Agent 兼容矩阵](docs/agent-matrix.md) · [Agent 事实核查](docs/agent-facts.md)
- [架构说明](docs/architecture.md) · [Ego Lite 接入](docs/ego-lite.md)
- [第三方依赖与许可证](docs/third-party.md)
- [安全策略](SECURITY.md) · [贡献指南](CONTRIBUTING.md) · [变更日志](CHANGELOG.md)

---

## 测试

```bash
python tests/run_all.py        # 全量回归：47 项
python tests/test_e2e_cli.py   # 端到端真实 CLI（无 stub）
```

当前：**47 项全部通过**。明细见 [验收报告](docs/verification-report.md)。

---

## 支持的城市

内置数据源（URL 均经实际访问验证）：

| 城市 | 市级源 | 省级兜底 | 实测可得的主要指标 |
|---|---|---|---|
| 苏州 | 苏州市统计局 2025 公报 | — | GDP、人口、人均 GDP、社零、旅游、工业 |
| 北京 | 北京市统计局 2025 公报 | —（直辖市） | GDP、人口、人均 GDP、社零、居民收入 |
| 上海 | 上海市统计局 2025 公报 | —（直辖市） | GDP、人口、社零、旅游、展览场次 |
| 广州 | 广州市统计局 2025 公报 | 广东省统计局 | GDP、人口、人均 GDP、社零、住宿餐饮零售、旅游 |
| 深圳 | 深圳市统计局 2025 公报 | 广东省统计局 | GDP、人口、人均 GDP、社零、住宿餐饮增加值 |
| 杭州 | 杭州市统计局 2025 公报 | 浙江省统计局 | GDP、人口、人均 GDP、社零、居民收入、住宿餐饮增加值 |
| 武汉 | 武汉市统计局 2025 公报 | 湖北省统计局 | GDP、人口、社零、居民收入 |
| 成都 | 成都市统计局 2025 公报 | 四川省统计局 | ⚠️ 暂不可得（见下） |

各市公报披露口径不同，**取不到的指标一律留空并写进 `missing.json`**，不推测填充。
例如上海未直接给出「人均地区生产总值」、武汉未给出人均 GDP，这些指标就记为缺失。

**成都目前取不到数据**：直连返回 HTTP 412（反爬），Ego Lite 渲染后只得到栏目壳
（正文由前端异步注入），页面也没有可下载的 PDF/DOCX 附件。系统会如实报告失败原因、
把 5 项指标全部记为缺失，并在测算阶段明确拒绝用默认值硬凑——不会产出看起来完整的假报告。

其它城市需先在 `core/expoflow/sources.py` 登记，否则采集阶段会明确报错（不跨城混用数据）。

---

## 采集升级策略

面对"渲染壳"站点，采集不再是一次性 HTTP 请求，而是按判据逐级升级：

```
1. 直连抓取（零依赖）
2. 判定：有效字符数 ≥ 1200 且能抽出 ≥ 2 个指标
3. 不够 → Ego Lite 动态渲染（依次尝试较短/较长等待）
4. 仍不够 → 找页面里的 PDF/DOCX 附件，下载后抽文本
5. 全都不行 → 返回失败，并逐条记录每一步的原因
```

关键设计：

- **没有 Ego Lite 也能跑**：直接跳过第 3 步并记录"跳过原因"，不报错、不影响 CI
- **没有 pypdf 也能跑**：PDF 附件标记为"未安装 pypdf"，其它类型照常
- **扫描件不糊弄**：整页图片的 PDF 没有文本层，会明确报"扫描件无文本层，需 OCR"
- **只看字符数不够**：壳页面纯导航也能有两千字，所以同时要求能解析出指标

> 实测：广东省统计局公报页正是"直连 612 字 → 渲染 375 字 → 附件是 29 页扫描件"，
> 链路跑到最后一步给出准确原因。要拿到数据需要 OCR，本项目不为此引入重型依赖。

---

## 已知限制

- 内置上述 8 个城市；其它城市需先在 `core/expoflow/sources.py` 登记，否则采集阶段会明确报错（不跨城混用数据）
- 省级兜底已接通，但多省统计局公报正文由 JS/附件承载，当前通常取不到可解析指标，因此回退多为空、缺失如实记录
- 成都因反爬 + 异步正文，暂不可采集（见上表）
- 扫描件公报需 OCR，本项目未内置
- macOS / Linux **未实机验证**（代码已处理路径与字体回退）
- 无内置 LLM 调用：语义理解由你的 Agent 完成，核心只做确定性计算与文件生成
- 竞品分析在无真实案例时会停在 `pending_evidence`，不生成虚构案例

---

## 许可证

MIT。第三方依赖许可证见 [docs/third-party.md](docs/third-party.md)。

## 免责声明

本项目提供流程与工具，不构成商业建议。
测算结果属模型预测，**不是**实际经营数据。对外交付前请自行审核。