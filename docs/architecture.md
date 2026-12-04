# 架构说明

## 设计目标

1. **一套核心，多款 Agent** —— 核心不含任何 Agent 专属调用
2. **不绑定浏览器** —— Ego Lite 可选，缺失时降级
3. **不绑定模型** —— 核心零 LLM 调用，测算与渲染是确定性代码
4. **按需安装** —— 只用 Word 就只装 python-docx
5. **数据可追溯** —— 契约在代码里强制，不靠自觉

## 分层

```
┌──────────────────────────────────────────────────────────┐
│  Agent 层（可选）                                          │
│  Pi / Codex / DSH / Qoder / AGY / WorkBuddy               │
│  职责：理解用户意图、编排调用、生成文本描述                  │
└────────────────────────┬─────────────────────────────────┘
                         │ CLI / Skill
┌────────────────────────▼─────────────────────────────────┐
│  适配层 adapters/                                          │
│  ├── agents/     6 款 Agent 的探测与入口                    │
│  └── research/   6 种检索后端的实现                         │
│  职责：桥接，不含业务逻辑                                    │
└────────────────────────┬─────────────────────────────────┘
                         │
┌────────────────────────▼─────────────────────────────────┐
│  核心层 core/expoflow/                                     │
│  paths     路径与配置（自动探测，不硬编码）                  │
│  research  检索路由与降级                                   │
│  data      数据台账（契约、去重、时效）                      │
│  extract   指标抽取                                        │
│  pipeline  采集管线                                        │
│  model     商业测算（三情景 + 敏感性）                       │
│  formula   Excel 公式求值（独立复算）                        │
│  workflow  阶段状态机                                       │
│  stages    各阶段执行器                                     │
│  deliver   交付物生成                                       │
│  audit     九项质量审核                                     │
│  render/   Word / Excel / PPT                              │
│  style     排版常量与跨平台字体                              │
│  runtime   依赖自检与运行模式                                │
│  职责：全部业务逻辑                                          │
└────────────────────────┬─────────────────────────────────┘
                         │
┌────────────────────────▼─────────────────────────────────┐
│  数据层                                                    │
│  projects/<id>/   项目隔离的数据                            │
│  knowledge/       跨项目知识库                              │
│  config/          配置                                     │
│  schemas/         JSON Schema 契约                          │
└──────────────────────────────────────────────────────────┘
```

## 关键决策

### 为什么核心用 Python 而不是 TypeScript

- 测算、统计、文档生成生态在 Python 更成熟
- 各 Agent 都能执行 shell，Python CLI 是通用调用面
- 不引入 Node 依赖，降低安装成本

### 为什么 Skill 不写具体工具调用

Skill 里写 `pi.registerTool` 就把 Skill 绑死到 Pi。
ExpoFlow 的 Skill 只描述"做什么、验收标准"，具体执行交给核心 CLI。
这样 6 款 Agent 共用一份 Skill。

### 为什么 Ego Lite 降级为可选

Ego Lite 解决的是 JS 渲染与登录态问题，不是所有项目都需要。
把它设为必需会让整个系统在没装它的机器上无法运行。
现在它只是一个后端，缺失时路由自动跳过。

### 为什么数据契约这么严

展会策划的数据要进商业决策，也要对外交付。
一条没来源的数字，在客户提问时无法回答，复盘时无法修正。
所以 13 个字段缺来源链接直接拒收——这比事后返工便宜。

### 为什么测算要独立复算

质量审核的第 5 项不是读 `model.json` 里已有的结果，
而是用相同参数重新跑一遍模型再比对。
这能抓出"手改过数字"或"模型代码被改坏"的情况。

## 数据流

```
外部页面
   ↓ (research.fetch, 多后端降级)
原始文本 → 01-原始数据/*.txt
   ↓ (extract, 正则抽取)
Extracted 指标
   ↓ (data.Ledger.add, 契约校验 + 去重 + 时效)
sources.json（台账）
   ↓ (cross_validate, 多来源比对)
verified / conflicted
   ↓ (model.run_model, 全 Python 计算)
model.json（三情景 + 敏感性 + 假设）
   ↓ (deliver, 读台账与模型)
Word / Excel / PPT
   ↓ (audit, 九项检查 + 独立复算)
audit_report.json
   ↓ (archive, 通过后)
knowledge/K-xxx.json
```

## 扩展点

| 想做的事 | 改哪里 |
|---|---|
| 加检索后端 | `adapters/research/<name>/backend.py` |
| 加 Agent 支持 | `adapters/agents/<name>/adapter.py` |
| 加城市数据源 | `core/expoflow/sources.py` |
| 改测算公式 | `core/expoflow/model.py` |
| 加阶段 | `core/expoflow/workflow.py` 的 `STAGES` + 对应 `stage_*` |
| 改报告样式 | `core/expoflow/style.py` + `render/*.py` |
| 加 Skill | `skills/<name>/SKILL.md` |

## 反模式（不要这样改）

| 反模式 | 问题 |
|---|---|
| 核心 import 某个 Agent 的包 | 破坏跨 Agent 承诺 |
| 硬编码 `D:\AI-Expo` | 破坏可移植性 |
| 把缺失值填 0 | 测算结论全错 |
| 放宽校验让测试通过 | 掩盖真实问题 |
| 为每个 Agent 复制一份 Skill | 维护 6 份，必然发散 |
| 让 Ego Lite 成为必需 | 大幅提高使用门槛 |
