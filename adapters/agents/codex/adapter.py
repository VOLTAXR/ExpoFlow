# -*- coding: utf-8 -*-
r"""Codex 适配层。

实测：
- 配置目录 `C:\Users\<user>\.codex`（含 skills / archived_sessions 等）
- 安装目录 `D:\codex`
- CLI: `C:\Users\<user>\.local\bin\codex.cmd`
- `~/.codex/skills/` 存在，含 `.system` 与多个 Skill
- `~/.codex/AGENTS.md` 存在（20KB），为全局指令文件

Codex 的项目级指令通过项目根 `AGENTS.md` 加载。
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


class CodexAdapter(AgentAdapter):
    id = "codex"
    name = "Codex"
    HOME_NAMES = [".codex", "codex", ".agents"]
    SKILLS_SUBPATHS = ["skills"]
    CLI_NAMES = ["codex"]
    PROJECT_CONFIG_NAMES = ["AGENTS.md"]
    SUPPORTS_PROMPT_COMMAND = False
    MCP_SUPPORT = "yes"

    def detect(self) -> AgentInfo:
        info = super().detect()
        if not info.skills_dir:
            shared = self.home / ".agents" / "skills"
            if shared.is_dir():
                info.skills_dir = str(shared)
                info.notes.append("回退到共享路径 ~/.agents/skills")
        if info.skills_dir:
            count = len([d for d in Path(info.skills_dir).iterdir()
                         if d.is_dir() and not d.name.startswith(".")])
            info.notes.append(f"skills 目录现有 {count} 个 Skill")
        global_agents = self.home / ".codex" / "AGENTS.md"
        if global_agents.exists():
            info.notes.append(f"全局指令文件存在：{global_agents}")
        if info.cli_works:
            info.notes.append(f"CLI 可用：{info.cli}")
            info.status = STATUS_ADAPTED
        elif info.installed:
            info.status = STATUS_PARTIAL
        return info

    def _notes(self, dirs: list[Path]) -> list[str]:
        return [
            "已确认 ~/.codex/skills/ 与 ~/.codex/AGENTS.md",
            "项目级指令通过项目根 AGENTS.md 加载",
            "CLI codex 可执行",
        ]

    def entry_hint(self) -> str:
        return ("# Codex 终端中执行\n"
                "python -m expoflow doctor\n"
                "# 或在项目根放 AGENTS.md 指向 skills/expo-manager/SKILL.md\n"
                "codex \"按 expo-manager skill 新建苏州展会项目\"")


register_adapter(CodexAdapter)
