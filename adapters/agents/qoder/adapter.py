# -*- coding: utf-8 -*-
r"""Qoder 适配层。

实测：
- `C:\Users\<user>\.qoder\skills\` 存在，内含多个 Skill
- 安装目录 `D:\Qoder CN`（Electron 应用，版本目录形式）
- 未发现 CLI

Skills 加载机制：已确认有 skills 目录，加载优先级待验证。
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


class QoderAdapter(AgentAdapter):
    id = "qoder"
    name = "Qoder"
    HOME_NAMES = [".qoder", "Qoder CN", ".agents"]
    SKILLS_SUBPATHS = ["skills"]
    CLI_NAMES = ["qoder"]
    PROJECT_CONFIG_NAMES = ["AGENTS.md", ".qoder/rules"]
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
            count = len([d for d in Path(info.skills_dir).iterdir() if d.is_dir()])
            info.notes.append(f"skills 目录现有 {count} 个 Skill")
        if info.installed:
            info.status = STATUS_ADAPTED
        return info

    def _notes(self, dirs: list[Path]) -> list[str]:
        return [
            "已确认 ~/.qoder/skills/ 存在",
            "Skill 加载优先级与项目级配置机制待验证",
            "无 CLI；通过终端执行 python -m expoflow 驱动",
        ]

    def entry_hint(self) -> str:
        return ("# Qoder 终端中执行\n"
                "python -m expoflow doctor\n"
                "# 或让 Qoder 读取 skills/expo-manager/SKILL.md 后按流程驱动")


register_adapter(QoderAdapter)
