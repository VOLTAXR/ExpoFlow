# -*- coding: utf-8 -*-
"""Agent 适配层公共入口。

用法：
    python -m expoflow_agents detect              # 探测全部 Agent
    python -m expoflow_agents matrix              # 输出兼容矩阵（Markdown）
    python -m expoflow_agents install --agent pi  # 安装 Skills 到指定 Agent
    python -m expoflow_agents uninstall --agent pi
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# 允许直接运行
_HERE = Path(__file__).resolve()
_REPO = _HERE.parents[2] if _HERE.parents[2].name == "core" else _HERE.parents[2]
if (_REPO / "core" / "expoflow").is_dir() and str(_REPO / "core") not in sys.path:
    sys.path.insert(0, str(_REPO / "core"))

from expoflow import paths as P  # noqa: E402

from ._base import STATUS_LABELS, all_adapters, detect_all, get_adapter  # noqa: E402


def cmd_detect(args) -> int:
    rows = detect_all()
    print(json.dumps({"agents": rows}, ensure_ascii=False, indent=2))
    return 0


def cmd_matrix(args) -> int:
    rows = detect_all()
    lines = [
        "# ExpoFlow · Agent 兼容矩阵",
        "",
        f"生成时间：{P.now_iso()}",
        "",
        "状态说明：",
        "",
        "| 状态 | 含义 |",
        "|---|---|",
    ]
    for k, v in STATUS_LABELS.items():
        lines.append(f"| `{k}` | {v} |")
    lines += [
        "",
        "| Agent | 已安装 | Skills 目录 | CLI | /命令 | MCP | 状态 |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['name']} | {'是' if r['installed'] else '否'} "
            f"| {_short(r.get('skills_dir'))} "
            f"| {_short(r.get('cli'))} "
            f"| {'支持' if r.get('prompt_command') else '不支持'} "
            f"| {r.get('mcp_support')} "
            f"| {r.get('status_label')} |"
        )
    lines += ["", "## 各 Agent 备注", ""]
    for r in rows:
        lines.append(f"### {r['name']} (`{r['id']}`)")
        lines.append("")
        for n in (r.get("notes") or ["—"]):
            lines.append(f"- {_clean(n)}")
        lines.append("")
    text = "\n".join(lines)
    out = P.ROOT / "docs" / "agent-matrix.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text + "\n", encoding="utf-8")
    print(text)
    print(f"\n写入 {out}")
    return 0


def _clean(s) -> str:
    import re
    t = str(s)
    t = re.sub(r"([A-Za-z]:\\Users\\)[^\\]+", r"\1<user>", t)
    t = re.sub(r"(/home/)[^/]+", r"\1<user>", t)
    return t


def _short(p) -> str:
    if not p:
        return "—"
    s = str(p)
    home = str(Path.home())
    if s.startswith(home):
        s = "~" + s[len(home):]
    # 不要把本机用户名写进公开文档：C:\Users\<name> / /home/<name>
    import re
    s = re.sub(r"([A-Za-z]:\\Users\\)[^\\]+", r"\1<user>", s)
    s = re.sub(r"(/home/)[^/]+", r"\1<user>", s)
    return f"`{s}`"


def cmd_install(args) -> int:
    agent = get_adapter(args.agent)
    if agent is None:
        print(f"[ERROR] 未知 Agent：{args.agent}；可用：{list(all_adapters())}",
              file=sys.stderr)
        return 2
    source = P.ROOT / "skills"
    if not source.is_dir():
        print(f"[ERROR] Skills 源目录不存在：{source}", file=sys.stderr)
        return 2
    res = agent.install_skills(source, Path(args.target) if args.target else None,
                               dry_run=args.dry_run)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


def cmd_uninstall(args) -> int:
    agent = get_adapter(args.agent)
    if agent is None:
        print(f"[ERROR] 未知 Agent：{args.agent}", file=sys.stderr)
        return 2
    names = args.skills.split(",") if args.skills else None
    res = agent.uninstall_skills(names, dry_run=args.dry_run)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


def cmd_shared(args) -> int:
    """安装到共享开放路径 ~/.agents/skills（一次装，多 Agent 用）。"""
    source = P.ROOT / "skills"
    dest_root = Path.home() / ".agents" / "skills"
    if not dest_root.parent.exists():
        print(f"[ERROR] 共享路径父目录不存在：{dest_root.parent}", file=sys.stderr)
        return 2
    plan, created, skipped = [], [], []
    for d in sorted(p for p in source.iterdir() if p.is_dir()):
        dest = dest_root / d.name
        plan.append({"skill": d.name, "dest": str(dest), "exists": dest.exists()})
    if args.dry_run:
        print(json.dumps({"dry_run": True, "target": str(dest_root), "planned": plan},
                         ensure_ascii=False, indent=2))
        return 0
    import shutil
    for item in plan:
        dest = Path(item["dest"])
        if dest.exists():
            skipped.append(item["skill"])
            continue
        shutil.copytree(source / item["skill"], dest)
        created.append(item["skill"])
    print(json.dumps({"target": str(dest_root), "created": created,
                      "skipped_existing": skipped}, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="expoflow-agents",
                                description="ExpoFlow Agent 适配管理")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("detect", help="探测全部 Agent").set_defaults(func=cmd_detect)
    sub.add_parser("matrix", help="生成兼容矩阵").set_defaults(func=cmd_matrix)
    ps = sub.add_parser("shared", help="安装到共享路径 ~/.agents/skills")
    ps.add_argument("--dry-run", action="store_true")
    ps.set_defaults(func=cmd_shared)

    pi = sub.add_parser("install", help="安装 Skills 到指定 Agent")
    pi.add_argument("--agent", required=True)
    pi.add_argument("--target", default=None)
    pi.add_argument("--dry-run", action="store_true")
    pi.set_defaults(func=cmd_install)

    pu = sub.add_parser("uninstall", help="从指定 Agent 移除 ExpoFlow Skills")
    pu.add_argument("--agent", required=True)
    pu.add_argument("--skills", default=None)
    pu.add_argument("--dry-run", action="store_true")
    pu.set_defaults(func=cmd_uninstall)

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:  # noqa: BLE001
        print(f"[ERROR] {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
