# ExpoFlow · Agent 兼容矩阵

生成时间：2026-12-04T15:26:40+08:00

状态说明：

| 状态 | 含义 |
|---|---|
| `verified` | 真实测试通过 |
| `partial` | 部分功能通过 |
| `adapted` | 仅完成适配 |
| `pending` | 待测试 |
| `unsupported` | 暂不支持 |

| Agent | 已安装 | Skills 目录 | CLI | /命令 | MCP | 状态 |
|---|---|---|---|---|---|---|
| AGY (Antigravity) | 是 | `~\.gemini\config\skills` | — | 不支持 | unknown | 仅完成适配 |
| Codex | 是 | `~\.codex\skills` | `~\.local\bin\codex.CMD` | 不支持 | yes | 仅完成适配 |
| DSH (DeepSeek Harness) | 是 | `~\.dsh\skills` | `D:\DeepSeek Harness\resources\runtime\cli\bin\dsh.CMD` | 不支持 | unknown | 真实测试通过 |
| Pi | 是 | `/home/<user>/.pi/agent/skills` | `/home/<user>/.local/bin/pi` | 支持 | yes | 仅完成适配 |
| Qoder | 是 | `~\.qoder\skills` | — | 不支持 | unknown | 仅完成适配 |
| WorkBuddy | 是 | `~\.workbuddy\skills` | — | 不支持 | unknown | 仅完成适配 |

## 各 Agent 备注

### AGY (Antigravity) (`agy`)

- 已确认 ~/.gemini/config/skills/ 存在
- 桌面端与 CLI 的能力差异待验证
- 指令加载文件名（GEMINI.md / AGENTS.md）待验证
- 插件目录 ~/.gemini/config/plugins 存在
- skills 目录现有 18 个 Skill
- 未发现 ~/.gemini/GEMINI.md，指令加载文件名待验证

### Codex (`codex`)

- 已确认 ~/.codex/skills/ 与 ~/.codex/AGENTS.md
- 项目级指令通过项目根 AGENTS.md 加载
- CLI codex 可执行
- skills 目录现有 20 个 Skill
- 全局指令文件存在：C:\Users\<user>\.codex\AGENTS.md
- CLI 可用：C:\Users\<user>\.local\bin\codex.CMD

### DSH (DeepSeek Harness) (`dsh`)

- 已确认 ~/.dsh/skills/ 存在
- CLI dsh 可执行，ExpoFlow 通过终端调用
- MCP 配置格式待验证
- skills 目录现有 60 个 Skill
- 端到端实测：2026-12-04（独立验收（DSH 内原生执行，非 Pi 代理）），证据见 docs/verification-report.md

### Pi (`pi`)

- Pi 位于 WSL；项目路径在 WSL 中为 /mnt/<盘符>/<路径>
- Pi 项目级 Skills 需项目信任：pi --approve 或 /trust
- Pi 支持 /命令（Prompt Templates），ExpoFlow 提供 /expo-* 入口
- Pi 运行在 WSL 中；Skills 路径为 WSL 侧 ~/.pi/agent/skills
- WSL 侧 skills 目录：/home/<user>/.pi/agent/skills（Windows 侧经 \\wsl$ 访问）

### Qoder (`qoder`)

- 已确认 ~/.qoder/skills/ 存在
- Skill 加载优先级与项目级配置机制待验证
- 无 CLI；通过终端执行 python -m expoflow 驱动
- skills 目录现有 18 个 Skill

### WorkBuddy (`workbuddy`)

- 已确认 ~/.workbuddy 存在（Electron 应用，含 plugins/connectors）
- ~/.workbuddy/skills 存在真实 Skill（chatcut 系列等）
- 项目级配置机制未验证
- 使用 WorkBuddy 自有 skills 目录
- 未发现 CLI；通过终端执行 python -m expoflow 驱动

