# ExpoFlow · Agent 兼容性事实核查

核查日期：2026-12-04
核查方式：本机实际文件系统检查 + 官方文档 + CLI 探测
核查人：ExpoFlow 建设过程

**本文件只记录实际验证过的内容。未验证项明确标注。**

---

## 一、本机实际安装情况

| Agent | 是否安装 | 实际路径 | 验证方式 |
|---|---|---|---|
| Pi | 是 | WSL `/home/<user>/.local/bin/pi` → `/mnt/d/AgentWorkspace/Shared/Scripts/pi-wrapper.sh` | `pi --version` → 1.7.0 |
| WorkBuddy | 是 | `C:\Users\<user>\.workbuddy` | 目录存在，无 CLI |
| Qoder | 是 | `D:\Qoder CN`、`C:\Users\<user>\.qoder` | 目录存在，无 CLI |
| DSH | 是 | `D:\DeepSeek Harness`、`C:\Users\<user>\.dsh` | `dsh.cmd` 存在 |
| Codex | 是 | `D:\codex`、`C:\Users\<user>\.codex` | `codex.cmd` 存在 |
| AGY (Antigravity) | 是 | `C:\Users\<user>\.gemini`、`D:\AgentWorkspace\Agents\Antigravity` | 目录存在，无 CLI |

---

## 二、Skills 加载路径（实测）

### 共享开放路径

`C:\Users\<user>\.agents\skills\` —— **33 个 Skill**，多款 Agent 共同读取。
结构为标准 `SKILL.md` + frontmatter（`name` / `description`）。

抽查 `caveman/SKILL.md` 确认格式：

```yaml
---
name: caveman
description: >
  Terse caveman voice: ...
---
```

### 各 Agent 私有路径

| Agent | 路径 | 数量 | 状态 |
|---|---|---|---|
| Pi | WSL `~/.pi/agent/skills/` | 7 | 实测存在 |
| Codex | `~/.codex/skills/` | 含 `.system` 等 | 实测存在 |
| DSH | `~/.dsh/skills/` | 含 chatcut-* 系列 | 实测存在 |
| Qoder | `~/.qoder/skills/` | 10+ | 实测存在 |
| AGY | `~/.gemini/config/skills/` | 19 | 实测存在 |
| WorkBuddy | 未发现独立 skills 目录 | — | **待验证** |

### 结论

- Agent Skills 规范（`SKILL.md` + frontmatter）是**事实上的跨 Agent 标准**
- 一份 Skill 放入 `~/.agents/skills/` 即可被多款 Agent 读取
- 无需为 6 款 Agent 复制 6 份

### 端到端实测记录

实测结果存放在 `adapters/agents/verification.json`，兼容矩阵的状态由它驱动，
不在代码里硬写 `verified`。

| Agent | 实测日期 | 范围 | 结果 |
|---|---|---|---|
| DSH | 2026-12-04 | Skills 加载、项目初始化、14 阶段全流程、采集、分析、测算、报告生成、中断恢复、归档 | **verified** |

其余五款**未做过端到端运行测试**，保持 `adapted`。
"路径能探测到"不等于"流程能跑通"，这两件事本文件分开记录。

实测细节与证据见 [verification-report.md](verification-report.md)。

---

## 三、项目级配置加载机制

| Agent | 机制 | 验证状态 |
|---|---|---|
| Pi | `.pi/skills/`、`.pi/prompts/`、`.pi/extensions/`、`.pi/settings.json`；需项目信任 | 官方文档 + 实测 |
| Codex | `AGENTS.md`（项目根）+ `~/.codex/AGENTS.md` | 实测文件存在 |
| DSH | `AGENTS.md`（工作区）+ skills 目录扫描 | 实测 |
| Qoder | `AGENTS.md` / rules 机制 | 目录存在，机制**待验证** |
| AGY | `GEMINI.md` 或 `AGENTS.md` | `GEMINI.md` **未发现**，机制**待验证** |
| WorkBuddy | 未知 | **待验证** |

---

## 四、Prompt Template（斜杠命令）机制

**仅 Pi 确认支持**：

- 路径：`~/.pi/agent/prompts/*.md`（用户级）/ `.pi/prompts/*.md`（项目级）
- 文件名即命令名，如 `review.md` → `/review`
- 支持 `$1`、`$ARGUMENTS`、`${1:-default}` 等替换
- 需要项目信任才加载项目级模板

**其它 Agent 不支持同名机制**，因此 ExpoFlow 不为它们伪造斜杠命令，
改为提供 CLI 入口 + Skill 入口。

---

## 五、MCP 支持

| Agent | MCP 配置文件 | 状态 |
|---|---|---|
| Pi | `~/.pi/agent/mcp.json` | 实测：已配置 codegraph |
| DSH | 待验证 | — |
| Codex | 待验证 | — |
| Qoder | 待验证 | — |
| AGY | 待验证 | — |
| WorkBuddy | 待验证 | — |

ExpoFlow 核心不依赖 MCP。MCP 仅作为可选检索入口。

---

## 六、CLI 可执行性

| Agent | CLI | 路径 | 实测 |
|---|---|---|---|
| Pi | `pi` | WSL `~/.local/bin/pi` | 是，v1.7.0 |
| DSH | `dsh` | `D:\DeepSeek Harness\resources\runtime\cli\bin\dsh.cmd` | 命令存在 |
| Codex | `codex` | `C:\Users\<user>\.local\bin\codex.cmd` | 命令存在 |
| Qoder | 无 CLI | — | — |
| AGY | 无 CLI（桌面端） | — | — |
| WorkBuddy | 无 CLI | — | — |

**核心洞察**：ExpoFlow 核心是 Python CLI，任何能执行 shell 的 Agent 都能驱动，
不依赖各 Agent 自身的 CLI。

---

## 七、未验证项汇总

以下能力**未做真实测试**，不得在文档中宣称已完成：

1. Qoder / AGY / WorkBuddy 是否自动扫描 `~/.agents/skills/`
2. Qoder / AGY / WorkBuddy 的项目级配置文件名与优先级
3. 六款 Agent 各自的 MCP 配置格式
4. WorkBuddy 的 Skill 加载机制
5. AGY 桌面端与 CLI 的能力差异
6. 各 Agent 对 Skill 中 `metadata` 扩展字段的容忍度

验证方法见 `docs/agent-verification.md`。
