#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ExpoFlow 交互式安装器（Windows / macOS / Linux）。

设计原则：
- 只装需要的：按用户选择安装可选依赖
- 不碰 C 盘：默认安装到当前目录，可自定义
- 不改全局配置：只写本工作区的配置文件
- 不覆盖已有内容：已存在的 Skill / 项目一律跳过
- 可预览：--dry-run 只显示计划不做修改

用法：
    python scripts/install.py                # 交互式
    python scripts/install.py --yes          # 非交互，全默认
    python scripts/install.py --dry-run      # 只看计划
    python scripts/install.py --home /path   # 指定工作区
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "core"))

OPTIONAL_EXTRAS = {
    "word": {"pkg": "python-docx", "label": "Word 报告生成", "size": "~15 MB"},
    "excel": {"pkg": "openpyxl", "label": "Excel 测算模型", "size": "~5 MB"},
    "ppt": {"pkg": "python-pptx", "label": "PPT 策划方案", "size": "~25 MB"},
    "pdf": {"pkg": "pypdf", "label": "PDF 读取", "size": "~3 MB"},
    "browser": {"pkg": "playwright", "label": "浏览器渲染检索（复用本机浏览器）", "size": "~40 MB"},
    "stats": {"pkg": "pandas", "label": "大表统计分析", "size": "~50 MB"},
    "duckdb": {"pkg": "duckdb", "label": "SQL 分析大文件", "size": "~40 MB"},
    "charts": {"pkg": "matplotlib", "label": "图表图片输出", "size": "~35 MB"},
}

AGENT_LABELS = {
    "pi": "Pi",
    "workbuddy": "WorkBuddy",
    "qoder": "Qoder",
    "dsh": "DSH (DeepSeek Harness)",
    "codex": "Codex",
    "agy": "AGY (Antigravity)",
}


# ---------------------------------------------------------------- 输出

class UI:
    @staticmethod
    def head(t: str) -> None:
        print(f"\n{'=' * 62}\n{t}\n{'=' * 62}")

    @staticmethod
    def step(t: str) -> None:
        print(f"\n▸ {t}")

    @staticmethod
    def ok(t: str) -> None:
        print(f"  ✓ {t}")

    @staticmethod
    def skip(t: str) -> None:
        print(f"  · {t}")

    @staticmethod
    def warn(t: str) -> None:
        print(f"  ! {t}")

    @staticmethod
    def err(t: str) -> None:
        print(f"  ✗ {t}")


def ask(prompt: str, default: str = "") -> str:
    if not sys.stdin.isatty():
        return default
    try:
        ans = input(f"{prompt}" + (f" [{default}]" if default else "") + ": ").strip()
        return ans or default
    except (EOFError, KeyboardInterrupt):
        print()
        return default


def ask_yes(prompt: str, default: bool = True) -> bool:
    if not sys.stdin.isatty():
        return default
    d = "Y/n" if default else "y/N"
    try:
        ans = input(f"{prompt} [{d}]: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return default
    if not ans:
        return default
    return ans in ("y", "yes", "是")


def ask_multi(prompt: str, options: dict[str, str], preset: list[str] | None = None) -> list[str]:
    """多选。返回选中的 key 列表。"""
    keys = list(options)
    print(f"\n{prompt}")
    for i, k in enumerate(keys, 1):
        mark = "✓" if preset and k in preset else " "
        print(f"  [{mark}] {i}. {k:10s} {options[k]}")
    if not sys.stdin.isatty():
        return preset or []
    ans = ask("选择（逗号分隔编号，回车用默认）", ",".join(
        str(keys.index(k) + 1) for k in (preset or [])))
    out = []
    for part in ans.replace(" ", "").split(","):
        if not part.isdigit():
            continue
        idx = int(part) - 1
        if 0 <= idx < len(keys):
            out.append(keys[idx])
    return out


# ---------------------------------------------------------------- 环境

def check_python() -> tuple[bool, str]:
    v = sys.version_info
    ok = v >= (3, 10)
    return ok, f"Python {v.major}.{v.minor}.{v.micro}"


def check_pip() -> tuple[bool, str]:
    """检查可用的包管理器。

    uv 创建的 venv 默认不含 pip，因此优先检测 uv，其次 pipx，最后 pip。
    """
    for cmd, label in (
        ([sys.executable, "-m", "pip"], "pip"),
        (["uv", "pip"], "uv"),
    ):
        try:
            proc = subprocess.run(cmd + ["--version"], capture_output=True, timeout=60)
            if proc.returncode == 0:
                return True, label
        except Exception:  # noqa: BLE001
            continue
    # 直接 import pip
    try:
        import pip  # noqa: F401
        return True, "pip"
    except ImportError:
        pass
    # 找 uv 可执行文件
    uv = shutil.which("uv")
    if uv:
        return True, "uv"
    return False, ""


def pip_install(pkg: str, use_pm: str) -> tuple[bool, str]:
    """按可用包管理器安装。"""
    try:
        if use_pm == "uv":
            uv = shutil.which("uv") or "uv"
            proc = subprocess.run([uv, "pip", "install", "--python", sys.executable, pkg],
                                  capture_output=True, text=True, timeout=600)
        else:
            proc = subprocess.run([sys.executable, "-m", "pip", "install", pkg],
                                  capture_output=True, text=True, timeout=600)
        return proc.returncode == 0, (proc.stderr or proc.stdout or "")[-400:]
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


def installed(pkg: str) -> bool:
    import importlib
    name = {"python-docx": "docx", "python-pptx": "pptx"}.get(pkg, pkg)
    try:
        importlib.import_module(name)
        return True
    except ImportError:
        return False


def detect_agents() -> dict:
    """探测已安装的 Agent。"""
    ada = REPO / "adapters"
    if not ada.is_dir():
        return {}
    if str(ada) not in sys.path:
        sys.path.insert(0, str(ada))
    try:
        import agents._base as A
        out = {}
        for aid in AGENT_LABELS:
            ad = A.get_adapter(aid)
            if ad is None:
                continue
            info = ad.detect()
            out[aid] = {
                "installed": info.installed,
                "skills_dir": info.skills_dir,
                "cli": info.cli,
            }
        return out
    except Exception as exc:  # noqa: BLE001
        UI.warn(f"Agent 探测失败：{exc}")
        return {}


# ---------------------------------------------------------------- 安装

def install_packages(pkgs: list[str], dry_run: bool, use_pm: str = "pip") -> dict:
    if not pkgs:
        return {"installed": [], "failed": []}
    if dry_run:
        return {"dry_run": True, "would_install": pkgs}

    UI.step(f"安装 {len(pkgs)} 个依赖包（使用 {use_pm}）")
    installed_ok, failed = [], []
    for pkg in pkgs:
        if installed(pkg):
            UI.skip(f"{pkg} 已安装")
            continue
        UI.ok(f"安装 {pkg} ...")
        ok, output = pip_install(pkg, use_pm)
        if ok and installed(pkg):
            installed_ok.append(pkg)
            UI.ok(f"{pkg} 完成")
        else:
            failed.append({"pkg": pkg, "error": output[-300:]})
            UI.err(f"{pkg} 失败：{output[-120:].strip()}")
    return {"installed": installed_ok, "failed": failed}


def install_skills_to_agents(agents: dict, selected: list[str], dry_run: bool) -> dict:
    ada = REPO / "adapters"
    if str(ada) not in sys.path:
        sys.path.insert(0, str(ada))
    import agents._base as A

    results = {}
    shared_done = False
    for aid in selected:
        info = agents.get(aid) or {}
        if not info.get("installed"):
            results[aid] = {"skipped": "未安装该 Agent"}
            UI.skip(f"{AGENT_LABELS[aid]}：未安装")
            continue
        adapter = A.get_adapter(aid)
        if adapter is None:
            results[aid] = {"error": "适配器缺失"}
            continue

        # Pi 在 WSL，Windows 侧无法直接复制 → 给出提示
        sd = info.get("skills_dir") or ""
        if sd.startswith("/home/"):
            results[aid] = {"manual": f"Pi 位于 WSL，请在 WSL 中执行：cp -r skills/* {sd}/"}
            UI.warn(f"{AGENT_LABELS[aid]}：在 WSL 中，需手动复制（命令已给出）")
            continue

        res = adapter.install_skills(REPO / "skills", dry_run=dry_run)
        results[aid] = res
        if res.get("ok"):
            n = len(res.get("created") or res.get("planned") or [])
            UI.ok(f"{AGENT_LABELS[aid]}：{n} 个 Skill → {res.get('target')}")
        else:
            UI.warn(f"{AGENT_LABELS[aid]}：{res.get('error', '跳过')}")
    return results


def write_local_config(home: Path, choices: dict, dry_run: bool) -> Path | None:
    """写工作区级配置（不碰全局配置）。"""
    cfg = {
        "version": "1.0",
        "generated_by": "scripts/install.py",
        "generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "research": {
            "priority": choices.get("research_priority", []),
        },
        "branding": {},
    }
    f = home / "config" / "expoflow.json"
    if dry_run:
        return f
    f.parent.mkdir(parents=True, exist_ok=True)
    if f.exists():
        UI.skip(f"配置已存在，保留原文件：{f}")
        return f
    f.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return f


def verify(home: Path) -> dict:
    """安装后自检。

    注意：cwd 必须是**代码所在仓库**的 core 目录，不是 home。
    `--home` 只指定工作区（projects/logs/config 放哪），
    不代表那里有 Python 包；用 home/core 会让自定义路径下必定失败。
    """
    env = dict(os.environ)
    env["EXPOFLOW_HOME"] = str(home)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("PYTHONUTF8", "1")
    core_dir = REPO / "core"
    if not core_dir.is_dir():
        return {"error": f"找不到核心包目录：{core_dir}"}
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "expoflow", "doctor"],
            capture_output=True, text=True, timeout=180,
            encoding="utf-8", errors="replace",
            cwd=str(core_dir), env=env,
        )
        out = (proc.stdout or "").strip()
        if out.startswith("{"):
            return json.loads(out)
        return {"error": f"doctor 输出无法解析：{(out or proc.stderr or '')[:200]}"}
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}


# ---------------------------------------------------------------- 主流程

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="ExpoFlow 安装器")
    ap.add_argument("--home", default=None, help="工作区目录（默认当前仓库）")
    ap.add_argument("--yes", action="store_true", help="非交互，使用默认选择")
    ap.add_argument("--dry-run", action="store_true", help="只显示计划")
    ap.add_argument("--skip-deps", action="store_true", help="不安装 Python 依赖")
    ap.add_argument("--skip-skills", action="store_true", help="不安装 Skills")
    ap.add_argument("--extras", default=None,
                    help="要安装的可选依赖，逗号分隔：word,excel,ppt,pdf,browser,stats")
    ap.add_argument("--agents", default=None,
                    help="要安装 Skills 的 Agent，逗号分隔；留空则交互选择")
    args = ap.parse_args(argv)

    home = Path(args.home).expanduser().resolve() if args.home else REPO
    non_interactive = args.yes or not sys.stdin.isatty()

    UI.head("ExpoFlow 安装器")
    print(f"  工作区: {home}")
    print(f"  平台:   {platform.system()} {platform.machine()}")
    print(f"  模式:   {'非交互' if non_interactive else '交互式'}"
          f"{' (dry-run)' if args.dry_run else ''}")

    # 1. Python 检查
    UI.step("检查 Python 环境")
    ok_py, py_info = check_python()
    if ok_py:
        UI.ok(py_info)
    else:
        UI.err(f"{py_info} —— 需要 3.10+")
        return 1
    pm_ok, pm_name = check_pip()
    if not pm_ok:
        UI.err("未找到可用的包管理器（pip / uv）")
        return 1
    UI.ok(f"包管理器: {pm_name}")

    # 2. 必需依赖
    UI.step("必需依赖")
    core_ok = True
    for pkg in ("pyyaml",):
        if installed(pkg):
            UI.ok(f"{pkg} 已安装")
        else:
            UI.warn(f"{pkg} 未安装（可用内置默认配置，但建议安装）")
            core_ok = False

    # 3. 可选依赖
    selected_extras: list[str] = []
    if not args.skip_deps:
        if args.extras:
            selected_extras = [x.strip() for x in args.extras.split(",") if x.strip() in OPTIONAL_EXTRAS]
        elif not non_interactive:
            preset = [k for k in ("word", "excel", "ppt") if not installed(OPTIONAL_EXTRAS[k]["pkg"])]
            selected_extras = ask_multi(
                "选择要安装的可选能力（回车用推荐：Word/Excel/PPT）",
                {k: f"{v['label']}  {v['size']}" for k, v in OPTIONAL_EXTRAS.items()},
                preset,
            )
        else:
            selected_extras = ["word", "excel", "ppt"]

    pkgs = [OPTIONAL_EXTRAS[k]["pkg"] for k in selected_extras if k in OPTIONAL_EXTRAS]
    dep_result = install_packages(pkgs, args.dry_run, pm_name)
    if not args.dry_run:
        for k in selected_extras:
            p = OPTIONAL_EXTRAS[k]["pkg"]
            if installed(p):
                UI.ok(f"{OPTIONAL_EXTRAS[k]['label']} 可用")

    # 4. Agent 探测与 Skills
    UI.step("探测已安装的 Agent")
    agents = detect_agents()
    for aid, info in agents.items():
        if info["installed"]:
            UI.ok(f"{AGENT_LABELS.get(aid, aid)}: {info.get('skills_dir') or info.get('cli') or '已安装'}")
        else:
            UI.skip(f"{AGENT_LABELS.get(aid, aid)}: 未发现")

    skill_result = {}
    if not args.skip_skills:
        found = [a for a, i in agents.items() if i["installed"]]
        if args.agents:
            chosen = [a.strip() for a in args.agents.split(",") if a.strip() in AGENT_LABELS]
        elif non_interactive:
            chosen = found
        else:
            chosen = ask_multi(
                "选择要安装 ExpoFlow Skills 的 Agent",
                {a: AGENT_LABELS.get(a, a) for a in found},
                found,
            ) if found else []
        if chosen:
            skill_result = install_skills_to_agents(agents, chosen, args.dry_run)
        else:
            UI.skip("未选择任何 Agent")

    # 5. 配置
    UI.step("写入工作区配置")
    priority = ["agent_native", "ego_lite", "search_mcp", "web_fetch", "local_files"]
    cfg_path = write_local_config(home, {"research_priority": priority}, args.dry_run)
    if cfg_path:
        UI.ok(f"配置: {cfg_path}")

    # 6. 自检
    report = {}
    if not args.dry_run:
        # 先把工作区骨架建出来（自定义 --home 时这些目录可能还不存在）
        for d in ("projects", "logs", "database", "knowledge/inbox", "config"):
            try:
                (home / d).mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                UI.warn(f"无法创建目录 {home / d}：{exc}")
        UI.step("安装后自检")
        report = verify(home)
        if report.get("ok"):
            UI.ok(f"自检通过，模式={report.get('mode')}")
        else:
            UI.warn(f"自检未全通过：{report.get('error') or '见下方详情'}")
            for c in report.get("checks", []):
                if not c.get("ok"):
                    UI.warn(f"  {c.get('check')}: {c.get('detail')}")

    # 7. 汇总
    UI.head("安装完成" if not args.dry_run else "安装计划（未执行）")
    print(f"  工作区: {home}")
    print(f"  依赖:   {len(dep_result.get('installed', []))} 个已装"
          f"{'，' + str(len(dep_result.get('failed', []))) + ' 个失败' if dep_result.get('failed') else ''}")
    if skill_result:
        installed_agents = [k for k, v in skill_result.items() if v.get("ok")]
        print(f"  Skills: 已装入 {len(installed_agents)} 个 Agent")

    print("\n下一步：")
    print(f"  cd {home}")
    print("  python -m expoflow doctor")
    print("  python -m expoflow new <城市> <商场>")
    print("  python -m expoflow auto <项目ID>")

    if args.dry_run:
        print("\n（dry-run：未做任何修改）")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
