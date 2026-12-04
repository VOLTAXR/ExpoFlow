# -*- coding: utf-8 -*-
r"""AGY (Antigravity) 适配层。

实测：
- 配置目录 `C:\Users\<user>\.gemini`（含 antigravity / config 子目录）
- `~/.gemini/config/skills/` 存在，含 19 个 Skill
- 安装目录 `D:\AgentWorkspace\Agents\Antigravity`
- 未发现 CLI
- `~/.gemini/GEMINI.md` **未发现**（待验证其指令加载文件名）

AGY 同时有桌面端；桌面端与 CLI 能力差异待验证。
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


class AgyAdapter(AgentAdapter):
    id = "agy"
    name = "AGY (Antigravity)"
    HOME_NAMES = [".gemini", "AgentWorkspace/Agents/Antigravity", ".agents"]
    SKILLS_SUBPATHS = ["config/skills", "skills"]
    CLI_NAMES = ["antigravity", "agy", "gemini"]
    PROJECT_CONFIG_NAMES = ["GEMINI.md", "AGENTS.md"]
    SUPPORTS_PROMPT_COMMAND = False
    MCP_SUPPORT = "unknown"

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
        gemini_md = self.home / ".gemini" / "GEMINI.md"
        if not gemini_md.exists():
            info.notes.append("未发现 ~/.gemini/GEMINI.md，指令加载文件名待验证")
        if info.installed:
            info.status = STATUS_ADAPTED
        return info

    def _notes(self, dirs: list[Path]) -> list[str]:
        return [
            "已确认 ~/.gemini/config/skills/ 存在",
            "桌面端与 CLI 的能力差异待验证",
            "指令加载文件名（GEMINI.md / AGENTS.md）待验证",
            "插件目录 ~/.gemini/config/plugins 存在",
        ]

    def entry_hint(self) -> str:
        return ("# AGY 终端或桌面端执行\n"
                "python -m expoflow doctor\n"
                "python -m expoflow auto <project>\n"
                "# 或将 skills 复制到 ~/.gemini/config/skills/")


register_adapter(AgyAdapter)
