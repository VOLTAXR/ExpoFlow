# 贡献指南

感谢参与 ExpoFlow。本项目对"数据可信"的要求高于对功能数量的要求，提交前请先读本文件。

## 开发环境

```bash
# 1. 克隆
git clone https://github.com/<your-fork>/expoflow.git
cd expoflow

# 2. 建虚拟环境（无 pip 的 uv venv 也可，安装器已适配）
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate

# 3. 装可选依赖
python scripts/install.py --extras word,excel,ppt

# 4. 自检
python -m expoflow doctor
```

## 提交前必须运行

```bash
python tests/test_core_engine.py
python tests/test_research_routing.py
python tests/validate_skills.py
python tests/run_acceptance.py
```

四项全绿才提 PR。**不要提交"跑通了"但没实际运行的说法。**

## 代码约定

- Python 3.10+，核心包不引入新的强依赖
- 核心 `core/expoflow/` 不得导入任何 Agent 专属模块
- 不硬编码盘符或绝对路径
- 新增可选依赖必须：缺失时降级而非崩溃，并在 `runtime.py` 的 `OPTIONAL_DEPS` 登记
- 写入一律走 `paths.write_text` / `write_json`（有工作区保护）

## 新增检索后端

1. 在 `adapters/research/<name>/backend.py` 实现
2. 必须继承 `research.Backend`，实现 `probe()` 与 `fetch()`
3. `probe()` 未安装时返回 `available=False` + 明确原因，不能抛异常
4. `fetch()` 返回统一 `FetchResult`
5. 模块末尾 `register(YourBackend())`
6. 在 `docs/research-backends.md` 补一行说明
7. **不得自动安装浏览器，不得自动调用付费服务**

## 新增 Agent 适配层

1. 在 `adapters/agents/<name>/adapter.py` 实现
2. 继承 `_base.AgentAdapter`，覆盖 `HOME_NAMES` / `SKILLS_SUBPATHS` / `CLI_NAMES`
3. `detect()` 不得虚构：探测不到就 `installed=False`
4. 状态只能是 `verified` / `partial` / `adapted` / `pending` / `unsupported`
5. **没有真实测试就不要标 `verified`**
6. 在 `docs/agent-facts.md` 补你的实测记录（含日期与验证方式）

## 新增 Skill

1. 目录 `skills/<name>/SKILL.md`，frontmatter 必须含 `name` 与 `description`
2. `name` 用连字符小写，且与目录名一致
3. description 必须同时说清"做什么"与"何时用"
4. 必须含：输入、执行规范、输出、验收标准 四节
5. 不得引用 Agent 专属工具名
6. 跑 `python tests/validate_skills.py` 必须通过

## 数据相关改动

任何影响数据可信度的改动需要额外说明：

| 改动 | 需要说明 |
|---|---|
| 新增数据分类 | 为什么现有枚举不够 |
| 放宽校验 | 为什么放宽是安全的 |
| 修改时效阈值 | 依据是什么 |
| 改动缺失值处理 | 是否仍然不填 0 |

**不接受**"为了跑通测试所以放宽校验"。

## 提交信息

```
<type>: <简短描述>

<可选正文：为什么改，改了什么影响>
```

type: `feat` / `fix` / `docs` / `test` / `refactor` / `chore`

## PR 要求

- 标题说明改动范围
- 正文包含：问题、方案、测试结果（贴真实输出）
- 涉及数据逻辑的改动附上审计影响
- 不要在一个 PR 里混入无关重构

## 不接受的贡献

- 编造测试结果
- 引入需要付费 API 但未说明的必需依赖
- 让核心包依赖某个 Agent
- 删除或弱化数据来源校验
- 提交真实项目数据或凭据

## 报告问题

用 Issue 模板。数据类问题请附：
- 项目 ID（模拟项目可公开）
- 相关数据条目 JSON
- 期望行为与实际行为
