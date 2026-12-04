# -*- coding: utf-8 -*-
"""Agent 适配层基类与探测框架。

设计原则：
- 每个适配层只做三件事：探测环境、给出加载路径、生成入口文件。
- 适配层不包含业务逻辑，业务全在 expoflow 核心包。
- 探测失败就是失败，不用假设值填充。
- 任何写操作都限制在工作区内（除了用户显式指定的 skills 安装目录）。
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

# 允许以 adapters/agents 包或独立脚本两种方式加载
try:
    from expoflow import paths as P
except ImportError:  # pragma: no cover
    _CORE = Path(__file__).resolve().parents[2] / "core"
    if str(_CORE) not in sys.path:
        sys.path.insert(0, str(_CORE))
    from expoflow import paths as P

# 状态枚举（与需求「兼容矩阵」一致）
STATUS_VERIFIED = "verified"            # 真实测试通过
STATUS_PARTIAL = "partial"              # 部分功能通过
STATUS_ADAPTED = "adapted"              # 仅完成适配，未真实测试
STATUS_PENDING = "pending"              # 待测试
STATUS_UNSUPPORTED = "unsupported"      # 暂不支持


STATUS_LABELS = {
    STATUS_VERIFIED: "真实测试通过",
    STATUS_PARTIAL: "部分功能通过",
    STATUS_ADAPTED: "仅完成适配",
    STATUS_PENDING: "待测试",
    STATUS_UNSUPPORTED: "暂不支持",
}

# ---------------------------------------------------------------- 实测记录
_VERIFICATION_CACHE: dict | None = None


def load_verification() -> dict:
    """读取 adapters/agents/verification.json（端到端实测记录）。

    没有记录 = 没测过 = adapted。不允许在代码里硬写 verified。
    """
    global _VERIFICATION_CACHE
    if _VERIFICATION_CACHE is None:
        path = Path(__file__).resolve().parent / "verification.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            _VERIFICATION_CACHE = data.get("verified") or {}
        except (OSError, json.JSONDecodeError):
            _VERIFICATION_CACHE = {}
    return _VERIFICATION_CACHE


def verification_for(agent_id: str) -> dict | None:
    return load_verification().get(agent_id)


@dataclass
class AgentInfo:
    id: str
    name: str
    installed: bool = False
    install_paths: list[str] = field(default_factory=list)
    cli: str | None = None
    cli_works: bool | None = None
    skills_dir: str | None = None
    project_config: str | None = None
    prompt_command: bool = False        # 是否支持 /命令 机制
    mcp_support: str = "unknown"        # yes / no / unknown
    notes: list[str] = field(default_factory=list)
    capabilities: dict = field(default_factory=dict)
    status: str = STATUS_PENDING

    def to_dict(self) -> dict:
        d = asdict(self)
        d["status_label"] = STATUS_LABELS.get(self.status, self.status)
        return d


class AgentAdapter:
    id = "base"
    name = "基础适配器"

    # 各 Agent 覆盖这些
    HOME_NAMES: list[str] = []
    SKILLS_SUBPATHS: list[str] = []
    CLI_NAMES: list[str] = []

    def __init__(self) -> None:
        self.home = Path.home()

    # -------------------------------------------------- 探测

    def _candidate_dirs(self) -> list[Path]:
        out: list[Path] = []
        for name in self.HOME_NAMES:
            p = Path(name)
            if not p.is_absolute():
                p = self.home / name
            out.append(p)
            # Windows 上 D 盘常见安装位置
            if os.name == "nt":
                for drive in ("D:", "C:"):
                    alt = Path(f"{drive}/") / name.lstrip("./")
                    out.append(alt)
        return out

    def detect(self) -> AgentInfo:
        info = AgentInfo(id=self.id, name=self.name)
        found_dirs = [d for d in self._candidate_dirs() if d.exists()]
        info.installed = bool(found_dirs) or bool(self._find_cli())
        info.install_paths = [str(d) for d in found_dirs]

        cli = self._find_cli()
        info.cli = cli
        if cli:
            info.cli_works = self._test_cli(cli)

        skills = self._find_skills_dir(found_dirs)
        info.skills_dir = str(skills) if skills else None

        cfg = self._find_project_config()
        info.project_config = cfg

        info.prompt_command = self.SUPPORTS_PROMPT_COMMAND
        info.mcp_support = self.MCP_SUPPORT
        info.notes = self._notes(found_dirs)
        info.status = self._status(info)
        return info

    SUPPORTS_PROMPT_COMMAND = False
    MCP_SUPPORT = "unknown"

    def _find_cli(self) -> str | None:
        for name in self.CLI_NAMES:
            found = shutil.which(name)
            if found:
                return found
        return None

    def _test_cli(self, cli: str) -> bool:
        import subprocess
        try:
            proc = subprocess.run([cli, "--version"], capture_output=True, timeout=20)
            return proc.returncode == 0
        except Exception:  # noqa: BLE001
            return False

    def _find_skills_dir(self, dirs: list[Path]) -> Path | None:
        for base in dirs:
            for sub in self.SKILLS_SUBPATHS:
                cand = base / sub
                if cand.is_dir():
                    return cand
        return None

    def _find_project_config(self) -> str | None:
        for name in self.PROJECT_CONFIG_NAMES:
            for loc in (P.ROOT / name, self.home / name):
                if loc.exists():
                    return str(loc)
        return None

    PROJECT_CONFIG_NAMES: list[str] = []

    def _notes(self, dirs: list[Path]) -> list[str]:
        return []

    def _status(self, info: AgentInfo) -> str:
        # 端到端实测记录优先级最高：只有 verification.json 里登记过才算 verified
        rec = verification_for(self.id)
        if rec:
            info.capabilities["verification"] = rec
            return rec.get("status") or STATUS_VERIFIED
        if not info.installed:
            return STATUS_PENDING
        if info.skills_dir:
            return STATUS_ADAPTED
        return STATUS_PARTIAL

    # -------------------------------------------------- 安装

    def install_skills(self, source: Path, target: Path | None = None,
                       dry_run: bool = False) -> dict:
        """把 ExpoFlow Skills 复制到该 Agent 的 skills 目录。

        只复制 skills/* 目录，不改动该目录里已有的其它 Skill。
        target 必须已存在；不存在时不自动创建（避免往陌生位置写目录）。
        """
        dest_root: Path | None = Path(target) if target else None
        if dest_root is None:
            found = self._find_skills_dir(self._candidate_dirs())
            dest_root = found if found else None
        if dest_root is None or not dest_root.exists():
            return {"ok": False,
                    "error": f"{self.name}：未找到已存在的 skills 目录，无法自动安装。"
                             f"请用 --target 指定，或参考 docs/agents/{self.id}.md 手动放置。"}

        planned: list[dict] = []
        for skill_dir in sorted(p for p in source.iterdir() if p.is_dir()):
            dest = dest_root / skill_dir.name
            planned.append({"skill": skill_dir.name,
                            "dest": str(dest),
                            "exists": dest.exists()})

        if dry_run:
            return {"ok": True, "dry_run": True, "target": str(dest_root),
                    "planned": planned}

        created, skipped = [], []
        for item in planned:
            src = source / item["skill"]
            dest = Path(item["dest"])
            if dest.exists():
                skipped.append(item["skill"])
                continue
            shutil.copytree(src, dest)
            created.append(item["skill"])
        return {"ok": True, "target": str(dest_root),
                "created": created, "skipped_existing": skipped}

    def uninstall_skills(self, names: list[str] | None = None,
                         dry_run: bool = False) -> dict:
        skills_dir = self._find_skills_dir(self._candidate_dirs())
        if not skills_dir:
            return {"ok": False, "error": "未找到 skills 目录"}
        targets = names or [p.name for p in (P.ROOT / "skills").iterdir() if p.is_dir()]
        removed, missing = [], []
        for n in targets:
            d = skills_dir / n
            if d.exists() and (d / "SKILL.md").exists():
                if not dry_run:
                    shutil.rmtree(d)
                removed.append(n)
            else:
                missing.append(n)
        return {"ok": True, "dry_run": dry_run, "removed": removed, "not_found": missing}

    # -------------------------------------------------- 入口

    def entry_hint(self) -> str:
        """给该 Agent 的最小启动指令。"""
        py = sys.executable or "python"
        return (f"{py} -m expoflow doctor\n"
                f"{py} -m expoflow new <城市> <商场>\n"
                f"{py} -m expoflow auto <project>")

    def capability_matrix_row(self) -> dict:
        info = self.detect()
        return info.to_dict()


# ---------------------------------------------------------------- 注册表

_ADAPTERS: dict[str, AgentAdapter] = {}


def register_adapter(adapter_cls: type[AgentAdapter]) -> type[AgentAdapter]:
    inst = adapter_cls()
    _ADAPTERS[inst.id] = inst
    return adapter_cls


def get_adapter(agent_id: str) -> AgentAdapter | None:
    return _ADAPTERS.get(agent_id)


def all_adapters() -> dict[str, AgentAdapter]:
    return dict(_ADAPTERS)


def load_agent_adapters() -> None:
    """加载 adapters/agents/*/adapter.py。"""
    import importlib.util

    base = P.ROOT / "adapters" / "agents"
    if not base.is_dir():
        return
    for d in sorted(base.iterdir()):
        if not d.is_dir():
            continue
        f = d / "adapter.py"
        if not f.exists():
            continue
        modname = f"expoflow_agent_{d.name}"
        if modname in sys.modules:
            continue
        try:
            spec = importlib.util.spec_from_file_location(modname, f)
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                sys.modules[modname] = mod
                spec.loader.exec_module(mod)
        except Exception as exc:  # noqa: BLE001
            P.log_event(None, "adapter", "warn",
                        f"Agent 适配器加载失败：{d.name}", error=str(exc))


def detect_all() -> list[dict]:
    rows = []
    for aid, ad in all_adapters().items():
        try:
            rows.append(ad.capability_matrix_row())
        except Exception as exc:  # noqa: BLE001
            rows.append({"id": aid, "name": aid, "installed": False,
                         "status": STATUS_PENDING,
                         "notes": [f"探测失败：{type(exc).__name__}: {exc}"]})
    return rows


load_agent_adapters()
