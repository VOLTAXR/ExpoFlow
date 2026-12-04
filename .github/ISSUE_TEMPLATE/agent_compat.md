---
name: Agent 兼容性报告
about: 报告某款 Agent 的实测结果（对兼容矩阵很重要）
title: "[Agent] <Agent 名称> - <实测结果>"
labels: agent-compat
assignees: ""
---

## Agent 信息

- 名称：
- 版本：
- 平台（Windows / macOS / Linux / WSL）：
- 是否有 CLI：

## 实测项目

请如实勾选**实际运行过**的项：

- [ ] 安装 Skills 成功（`python -m expoflow agents install --agent <id>`）
- [ ] Agent 能自动发现 ExpoFlow 的 Skill
- [ ] Agent 能执行 `python -m expoflow doctor`
- [ ] Agent 能新建项目（`python -m expoflow new`）
- [ ] Agent 能跑完整工作流（`python -m expoflow auto`）
- [ ] Agent 能读取 AGENTS.md
- [ ] Agent 能使用 MCP（如适用）

## 探测输出

```bash
python -m expoflow agents detect
```

```json
粘贴该 Agent 的条目
```

## Skills 路径

- 实际路径：
- 是否需要额外配置才能被发现：
- 是否与其它 Agent 共用路径：

## 遇到的问题

<!-- 报错、警告、行为不符 -->

## 未能验证的部分

<!-- 重要：明确写出哪些没能测，不要含糊 -->

## 建议的矩阵状态

- [ ] `verified` — 全流程真实跑通
- [ ] `partial` — 部分功能通过（说明哪些）
- [ ] `adapted` — 只确认了路径，未真实运行
- [ ] `pending` — 待测试
- [ ] `unsupported` — 不支持（说明原因）
