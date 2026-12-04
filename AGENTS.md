# AI-Expo / ExpoFlow 工作区指令

本文件为 ExpoFlow 工作区的 Agent 指令。任何支持 `AGENTS.md` 的 Agent
（Codex / DSH / Pi / Qoder / AGY / WorkBuddy）加载本目录时会读到。

## 这是什么

跨 Agent 的机器人展会策划工作流。核心是 Python，不绑定任何 Agent。

## 快速开始

```bash
# 1. 环境自检
python -m expoflow doctor

# 2. 新建项目（默认模拟项目）
python -m expoflow new 苏州 龙湖星湖天街 --seq T01

# 3. 跑完整流程（会在人工确认处停下）
python -m expoflow auto <项目ID>

# 4. 确认后继续
python -m expoflow approve <项目ID> --note "确认内容"
python -m expoflow auto <项目ID> --stages human_confirm,deliver,quality_audit,archive
```

## 目录

| 目录 | 内容 |
|---|---|
| `core/expoflow/` | 核心包（业务逻辑，与 Agent 无关） |
| `skills/` | 12 个专业 Skill（Agent Skills 规范） |
| `adapters/agents/` | 6 款 Agent 适配层 |
| `adapters/research/` | 6 种检索后端 |
| `workflows/robot-expo/` | 工作流定义 |
| `schemas/` | JSON Schema |
| `projects/` | 项目数据（不进公开仓库） |
| `knowledge/` | 全局知识库 |
| `tests/` | 测试套件 |

## 硬性规则

1. **数据必须有来源**：每条数据带 http(s) 原始链接，缺失即拒收
2. **缺失留空**：不用 0 或经验值填充，写进 `missing.json`
3. **不编造商场内部数据**：销售额、租金、租户结构只能由商场提供
4. **不假设设备**：无设备清单时只写能力需求，不指定型号
5. **数值靠 Python 算**：不使用语言模型心算
6. **预测不当事实**：模型输出分类为 `model_estimate`，不得写入历史
7. **人工闸门必须真过**：`deliver` 前必须 `approve`
8. **审核不过不归档**：`quality_audit` 必须 `pass`

## 三种运行模式

| 模式 | 条件 |
|---|---|
| `offline` | 只有本地资料，无网络 |
| `basic` | 有网页抓取能力，无 Ego Lite |
| `enhanced` | Ego Lite 可用（浏览器渲染） |

Ego Lite 是可选增强，不是必需依赖。

## 常用命令

```bash
python -m expoflow status <project>        # 阶段状态
python -m expoflow resume <project>        # 断点续跑
python -m expoflow stage <stage> <project> # 单阶段
python -m expoflow log <project> -n 50     # 日志
python -m expoflow ledger <project>        # 数据台账
python -m expoflow missing <project>       # 缺失指标
python -m expoflow research probe          # 检索能力
python -m expoflow agents detect           # Agent 探测
```

## 测试

```bash
python tests/test_core_engine.py        # 核心引擎
python tests/test_research_routing.py   # 检索路由
python tests/validate_skills.py         # Skills 规范
python tests/run_acceptance.py          # 项目验收
```

## 不要做

- 不要为某个 Agent 单独复制一份 Skill
- 不要硬编码盘符路径（用 `EXPOFLOW_HOME` 或自动探测）
- 不要在工作区外写文件（有写入保护）
- 不要把真实项目数据提交到公开仓库
- 不要伪造测试结果
