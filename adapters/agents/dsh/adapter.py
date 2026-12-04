# -*- coding: utf-8 -*-
r"""DSH (DeepSeek Harness) 适配层。

实测：
- 安装目录 `D:\DeepSeek Harness`
- 配置目录 `C:\Users\<user>\.dsh`（profiles / skills / runtimes 等）
- CLI: `D:\DeepSeek Harness\resources\runtime\cli\bin\dsh.cmd`
- `~/.dsh/skills/` 存在，内含大量 Skill（chatcut-* 等）

DSH 的 skills 目录结构与 Agent Skills 规范一致。
"""
from __future__ import annotations

import shutil
from pathlib import Path

from agents._base import (
    AgentAdapter,
    AgentInfo,
    STATUS_ADAPTED,
    STATUS_PARTIAL,
    STATUS_VERIFIED,
    register_adapter,
    verification_for,
)


class DshAdapter(AgentAdapter):
    id = "dsh"
    name = "DSH (DeepSeek Harness)"
    HOME_NAMES = [".dsh", "DeepSeek Harness", ".agents"]
    SKILLS_SUBPATHS = ["skills"]
    CLI_NAMES = ["dsh"]
    PROJECT_CONFIG_NAMES = ["AGENTS.md", ".dsh"]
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
        # 已有端到端实测记录时保持 verified，不被探测结果降级
        rec = verification_for(self.id)
        if rec:
            info.status = rec.get("status", STATUS_VERIFIED)
            info.notes.append(
                f"端到端实测：{rec.get('verified_at')}（{rec.get('verified_by')}）"
                f"，证据见 {rec.get('evidence')}")
            info.capabilities["verification"] = rec
        elif info.cli_works:
            info.notes.append(f"CLI 可用：{info.cli}")
            info.status = STATUS_ADAPTED
        elif info.installed:
            info.status = STATUS_PARTIAL
        return info

    def _notes(self, dirs: list[Path]) -> list[str]:
        return [
            "已确认 ~/.dsh/skills/ 存在",
            "CLI dsh 可执行，ExpoFlow 通过终端调用",
            "MCP 配置格式待验证",
        ]

    def entry_hint(self) -> str:
        return ("# DSH 终端中执行\n"
                "python -m expoflow doctor\n"
                "python -m expoflow auto <project>\n"
                "# DSH 的 skills 目录可自动扫描 expoflow 的 SKILL.md")


register_adapter(DshAdapter)
