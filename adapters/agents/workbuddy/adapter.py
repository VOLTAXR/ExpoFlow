# -*- coding: utf-8 -*-
r"""WorkBuddy 适配层。

实测：`C:\Users\<user>\.workbuddy` 目录存在（app / cache / plugins / connectors 等）。
未发现独立 skills 目录，也未发现 CLI。

因此本适配器：
- 探测安装目录，如实报告
- Skills 安装走共享路径 `~/.agents/skills/`（与其它 Agent 共用）
- 入口提供 CLI 方式（WorkBuddy 可执行 shell）
- 状态标记为 partial / adapted，不宣称已验证
"""
from __future__ import annotations

from pathlib import Path

from agents._base import (
    AgentAdapter,
    AgentInfo,
    STATUS_ADAPTED,
    STATUS_PARTIAL,
    register_adapter,
)


class WorkBuddyAdapter(AgentAdapter):
    id = "workbuddy"
    name = "WorkBuddy"
    # .workbuddy 优先：实测该目录下有真实的 skills（chatcut 系列等）
    HOME_NAMES = [".workbuddy", ".agents"]
    SKILLS_SUBPATHS = ["skills"]
    CLI_NAMES = ["workbuddy"]
    PROJECT_CONFIG_NAMES = ["AGENTS.md"]
    SUPPORTS_PROMPT_COMMAND = False
    MCP_SUPPORT = "unknown"

    def detect(self) -> AgentInfo:
        info = super().detect()
        # 若 .workbuddy/skills 存在，使用它；否则回退共享路径
        own = self.home / ".workbuddy" / "skills"
        if own.is_dir():
            info.skills_dir = str(own)
            info.notes.append("使用 WorkBuddy 自有 skills 目录")
        else:
            shared = self.home / ".agents" / "skills"
            if shared.is_dir():
                info.skills_dir = str(shared)
                info.notes.append("使用共享开放路径 ~/.agents/skills（多 Agent 共用）")
        if info.installed and not info.cli:
            info.notes.append("未发现 CLI；通过终端执行 python -m expoflow 驱动")
        if info.installed:
            info.status = STATUS_ADAPTED if info.skills_dir else STATUS_PARTIAL
        return info

    def _notes(self, dirs: list[Path]) -> list[str]:
        return [
            "已确认 ~/.workbuddy 存在（Electron 应用，含 plugins/connectors）",
            "~/.workbuddy/skills 存在真实 Skill（chatcut 系列等）",
            "项目级配置机制未验证",
        ]

    def entry_hint(self) -> str:
        return ("# WorkBuddy 内执行终端命令\n"
                "python -m expoflow doctor\n"
                "python -m expoflow new <城市> <商场>\n"
                "python -m expoflow auto <project>")


register_adapter(WorkBuddyAdapter)
