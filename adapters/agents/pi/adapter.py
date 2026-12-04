# -*- coding: utf-8 -*-
"""Pi 适配层。

Pi 是 ExpoFlow 的开发环境，其能力已实测：
- Skills：`~/.pi/agent/skills/`（用户级）、`.pi/skills/`（项目级，需信任）
- Prompt Templates：`~/.pi/agent/prompts/*.md` → `/命令`
- Extensions：`~/.pi/agent/extensions/*.ts`
- MCP：`~/.pi/agent/mcp.json`
- 项目信任：`~/.pi/agent/trust.json`，`pi --approve` 可单次授权

注意：Pi 运行在 WSL 时，Windows 路径需转换为 /mnt/d/... 形式。
本适配器只用 glob 探测，不硬编码盘符。
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from agents._base import (
    AgentAdapter,
    AgentInfo,
    STATUS_ADAPTED,
    STATUS_PARTIAL,
    register_adapter,
)


class PiAdapter(AgentAdapter):
    id = "pi"
    name = "Pi"
    HOME_NAMES = [".pi/agent", ".pi"]
    SKILLS_SUBPATHS = ["skills"]
    CLI_NAMES = ["pi"]
    PROJECT_CONFIG_NAMES = [".pi", "AGENTS.md"]
    SUPPORTS_PROMPT_COMMAND = True
    MCP_SUPPORT = "yes"

    def _candidate_dirs(self) -> list[Path]:
        """Pi 可能在 WSL，本机路径需从注册表/常见位置推断。"""
        out = super()._candidate_dirs()
        # 已知的 WSL 挂载位置（通过 Windows 可访问的 9p 挂载点）
        for p in (
            Path("/home") / os.environ.get("USER", "") / ".pi" / "agent",
            Path.home() / ".pi" / "agent",
        ):
            if p.exists():
                out.append(p)
        return out

    def detect(self) -> AgentInfo:
        info = super().detect()

        # Pi 在 WSL 时，Windows 侧看不到 ~/.pi，改用 pi 命令探测
        wsl_pi = self._find_wsl_pi()
        if wsl_pi and not info.installed:
            info.installed = True
            info.cli = wsl_pi
            info.cli_works = True
            info.notes.append("Pi 运行在 WSL 中；Skills 路径为 WSL 侧 ~/.pi/agent/skills")

        # Pi 在 WSL：真实 skills 目录需经 wsl 查询
        if info.installed and not info.skills_dir:
            wsl_skills = self._find_wsl_skills()
            if wsl_skills:
                info.skills_dir = wsl_skills
                info.notes.append(f"WSL 侧 skills 目录：{wsl_skills}（Windows 侧经 \\\\wsl$ 访问）")

        if info.installed:
            info.status = STATUS_ADAPTED
        return info

    @staticmethod
    def _find_wsl_skills() -> str | None:
        """查询 WSL 中 Pi 的 skills 目录是否存在。"""
        if os.name != "nt":
            p = Path.home() / ".pi" / "agent" / "skills"
            return str(p) if p.is_dir() else None
        try:
            proc = subprocess.run(
                ["wsl.exe", "-e", "bash", "-lc",
                 "test -d ~/.pi/agent/skills && echo ~/.pi/agent/skills"],
                capture_output=True, timeout=25,
            )
            if proc.returncode == 0:
                out = proc.stdout.decode("utf-8", errors="replace").strip()
                return out or None
        except Exception:  # noqa: BLE001
            return None
        return None

    @staticmethod
    def _find_wsl_pi() -> str | None:
        """通过 wsl.exe 检测 Pi 是否可用。"""
        if os.name != "nt":
            return shutil.which("pi")
        try:
            proc = subprocess.run(
                ["wsl.exe", "-e", "bash", "-lc", "command -v pi"],
                capture_output=True, timeout=25,
            )
            if proc.returncode == 0:
                out = proc.stdout.decode("utf-8", errors="replace").strip()
                return out or None
        except Exception:  # noqa: BLE001
            return None
        return None

    def _notes(self, dirs: list[Path]) -> list[str]:
        notes = []
        if self._find_wsl_pi():
            notes.append("Pi 位于 WSL；项目路径在 WSL 中为 /mnt/<盘符>/<路径>")
            notes.append("Pi 项目级 Skills 需项目信任：pi --approve 或 /trust")
        notes.append("Pi 支持 /命令（Prompt Templates），ExpoFlow 提供 /expo-* 入口")
        return notes

    def entry_hint(self) -> str:
        wsl = self._find_wsl_pi()
        if wsl:
            return ("# 在 WSL 中执行（Pi 所在环境）\n"
                    "cd /mnt/<盘符>/AI-Expo\n"
                    "python3 -m expoflow doctor\n"
                    "pi --approve    # 首次需信任项目以加载 .pi/skills\n"
                    "# 或在 Pi 内使用 /expo-new 等命令")
        py = "python"
        return (f"{py} -m expoflow doctor\n"
                f"pi --approve\n"
                f"# Pi 内使用 /expo-new /expo-auto 等命令")


register_adapter(PiAdapter)
