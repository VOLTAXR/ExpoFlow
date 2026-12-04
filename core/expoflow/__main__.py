#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ExpoFlow 统一命令行入口。

这是所有 Agent 的公共调用面：CLI 可用，任何支持终端执行的 Agent 都能驱动
完整工作流，无需安装 Pi 或任何 Agent 专属扩展。

用法：
  python -m expoflow doctor
  python -m expoflow new 苏州 龙湖星湖天街 --seq T01
  python -m expoflow auto <project>
  python -m expoflow resume <project>
  python -m expoflow stage <stage> <project> [--force]
  python -m expoflow status <project>
  python -m expoflow approve <project> --note "..."
  python -m expoflow research probe
  python -m expoflow research fetch URL --extract text
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _boot():
    """允许直接从源码运行（未 pip install 时）。

    支持三种调用方式：
      - cd core && python -m expoflow ...      （包目录内）
      - 仓库根目录 python core/expoflow/__main__.py ...（脚本方式）
      - PYTHONPATH 已包含 core 目录
    """
    here = Path(__file__).resolve()
    # here.parents[0] = core/expoflow ; parents[1] = core ; parents[2] = 仓库根
    for cand in (here.parents[1], here.parents[2], here.parents[0]):
        if (cand / "expoflow" / "__init__.py").exists():
            if str(cand) not in sys.path:
                sys.path.insert(0, str(cand))
            return
    # 兜底：core 目录本身
    core_dir = here.parents[1]
    if str(core_dir) not in sys.path:
        sys.path.insert(0, str(core_dir))


_boot()

from expoflow import paths as P  # noqa: E402


def _out(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))


def _human(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))


# ---------------------------------------------------------------- doctor

def cmd_doctor(args) -> int:
    from expoflow import runtime
    report = runtime.doctor()
    _out(report)
    return 0 if report["ok"] else 1


def cmd_capabilities(args) -> int:
    from expoflow import research
    caps = research.detect_capabilities()
    _out(caps)
    return 0


# ---------------------------------------------------------------- 项目

def cmd_new(args) -> int:
    from expoflow import data as E
    pid = P.make_project_id(args.city, args.mall, args.seq)
    pdir = P.projects_root() / pid
    if pdir.exists():
        P.fail(f"项目已存在：{pid}")

    for sub in P.PROJECT_SUBDIRS:
        (pdir / sub).mkdir(parents=True, exist_ok=True)

    proj = {
        "schema": "expoflow.project/1.0",
        "project_id": pid,
        "city": args.city,
        "mall": args.mall,
        "created_at": P.now_iso(),
        "updated_at": P.now_iso(),
        "simulated": not args.real,
        "status": "created",
        "budget": None,
        "robot_list": [],
        "model_overrides": {},
        "note": "模拟测试项目" if not args.real else "真实项目",
    }
    P.write_json(pdir / "project.json", proj)
    P.write_json(pdir / "status.json", {
        "schema": "expoflow.status/1.0",
        "project_id": pid,
        "created_at": P.now_iso(),
        "stages": {},
        "human_gate": {"approved": False, "approved_at": None, "by": None, "note": None},
    })
    E.Ledger(pid)
    P.log_event(pid, "init", "info", "项目已创建")
    _out({"project_id": pid, "path": str(pdir), "simulated": not args.real})
    return 0


def cmd_list(args) -> int:
    rows = []
    for pid in P.list_projects():
        pdir = P.projects_root() / pid
        proj = P.read_json(pdir / "project.json", default={}) or {}
        st = P.read_json(pdir / "status.json", default={}) or {}
        stages = st.get("stages", {})
        rows.append({
            "project_id": pid,
            "city": proj.get("city"),
            "mall": proj.get("mall"),
            "simulated": proj.get("simulated"),
            "stages_done": sum(1 for v in stages.values() if v.get("status") == "done"),
            "human_approved": (st.get("human_gate") or {}).get("approved", False),
        })
    _out({"count": len(rows), "projects": rows})
    return 0


# ---------------------------------------------------------------- 工作流

def cmd_auto(args) -> int:
    from expoflow import workflow as W
    P.project_dir(args.project)
    wf = W.Workflow(args.project)
    stages = args.stages.split(",") if args.stages else None
    res = wf.run_all(stages=stages, force=args.force)
    _out({"results": res["results"], "summary": res["status"]})
    return 0 if all(r.get("status") in ("done", "skipped") for r in res["results"]) else 1


def cmd_resume(args) -> int:
    from expoflow import workflow as W
    res = W.Workflow(args.project).resume()
    _out({"results": res["results"], "summary": res["status"]})
    return 0 if all(r.get("status") in ("done", "skipped") for r in res["results"]) else 1


def cmd_stage(args) -> int:
    from expoflow import workflow as W
    wf = W.Workflow(args.project)
    try:
        res = wf.run_stage(args.stage, force=args.force)
    except W.StageBlocked as exc:
        _out({"stage": args.stage, "status": "blocked", "error": str(exc)})
        return 2
    _out(res)
    return 0 if res.get("status") in ("done", "skipped") else 1


def cmd_status(args) -> int:
    from expoflow import workflow as W
    st = W.load_status(args.project)
    summary = W.Workflow(args.project).summary()
    rows = []
    for s in W.STAGES:
        node = st["stages"].get(s, {})
        rows.append({"stage": s, "label": W.STAGE_LABELS.get(s, s),
                     "status": node.get("status", "pending"),
                     "attempts": node.get("attempts", 0),
                     "updated_at": node.get("updated_at")})
    _out({"project_id": args.project, "human_gate": summary["human_gate"],
          "summary": summary, "stages": rows})
    return 0


def cmd_log(args) -> int:
    rows = P.read_log(args.project, limit=args.n)
    for r in rows:
        extra = ""
        if r.get("extra"):
            extra = " " + json.dumps(r["extra"], ensure_ascii=False)[:160]
        print(f"{r['ts']} [{r['level']:5s}] {r['stage']:18s} {r['message']}{extra}")
    return 0


def cmd_approve(args) -> int:
    from expoflow import workflow as W
    st = W.load_status(args.project)
    st["human_gate"] = {"approved": True, "approved_at": P.now_iso(),
                        "by": args.by, "note": args.note}
    W.save_status(args.project, st)
    target = P.project_dir(args.project) / "06-展会策划"
    target.mkdir(parents=True, exist_ok=True)
    P.write_json(target / "human_gate.json", st["human_gate"])
    P.log_event(args.project, "human_confirm", "info", "人工确认通过", note=args.note)
    _out({"project_id": args.project, "human_gate": st["human_gate"]})
    return 0


def cmd_reject(args) -> int:
    from expoflow import workflow as W
    st = W.load_status(args.project)
    st["human_gate"] = {"approved": False, "approved_at": None,
                        "by": args.by, "note": args.note}
    W.save_status(args.project, st)
    P.log_event(args.project, "human_confirm", "warn", "人工确认被驳回", note=args.note)
    _out({"project_id": args.project, "human_gate": st["human_gate"]})
    return 0


def cmd_reset(args) -> int:
    from expoflow import workflow as W
    affected = W.Workflow(args.project).reset_from(args.stage, include_self=True)
    _out({"reset": affected})
    return 0


# ---------------------------------------------------------------- 检索

def cmd_research_probe(args) -> int:
    from expoflow import research
    _out({"capabilities": research.detect_capabilities(),
          "resolved_order": research.resolve_backends(),
          "available": [s.to_dict() for s in research.available_backends()]})
    return 0


def cmd_research_fetch(args) -> int:
    from expoflow import research
    res = research.fetch(args.url, extract=args.extract, mode=args.mode,
                         preferred=args.backend.split(",") if args.backend else None,
                         timeout_ms=args.timeout)
    payload = res.to_dict()
    if not args.full:
        payload.pop("tables", None)
        payload["text"] = (res.text or "")[: args.chars]
    _out(payload)
    return 0 if res.ok else 1


def cmd_research_offline(args) -> int:
    from expoflow import research
    import importlib.util
    base = P.ROOT / "adapters" / "research" / "local-files" / "backend.py"
    spec = importlib.util.spec_from_file_location("ef_local", base)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["ef_local"] = mod
    spec.loader.exec_module(mod)
    _out({"inventory": mod.inventory(), "documents": mod.list_offline_documents()})
    return 0


# ---------------------------------------------------------------- Agent 适配

def _load_agent_module():
    """加载 adapters/agents 包（不在 sys.path 里，需显式加入）。"""
    ada = P.ROOT / "adapters"
    if not ada.is_dir():
        P.fail(f"适配层目录不存在：{ada}")
    if str(ada) not in sys.path:
        sys.path.insert(0, str(ada))
    import agents._base as A
    return A


def cmd_agents_detect(args) -> int:
    A = _load_agent_module()
    _out({"agents": A.detect_all()})
    return 0


def cmd_agents_matrix(args) -> int:
    ada = P.ROOT / "adapters"
    if str(ada) not in sys.path:
        sys.path.insert(0, str(ada))
    from agents import __main__ as agent_cli
    return agent_cli.main(["matrix"])


def cmd_agents_install(args) -> int:
    A = _load_agent_module()
    adapter = A.get_adapter(args.agent)
    if adapter is None:
        _out({"error": f"未知 Agent：{args.agent}",
              "available": list(A.all_adapters())})
        return 2
    res = adapter.install_skills(P.ROOT / "skills",
                                 Path(args.target) if args.target else None,
                                 dry_run=args.dry_run)
    _out(res)
    return 0 if res.get("ok") else 1


def cmd_agents_uninstall(args) -> int:
    A = _load_agent_module()
    adapter = A.get_adapter(args.agent)
    if adapter is None:
        _out({"error": f"未知 Agent：{args.agent}"})
        return 2
    names = args.skills.split(",") if args.skills else None
    res = adapter.uninstall_skills(names, dry_run=args.dry_run)
    _out(res)
    return 0 if res.get("ok") else 1


def cmd_agents_shared(args) -> int:
    """安装到共享开放路径 ~/.agents/skills：装一次，多 Agent 共用。"""
    import shutil
    source = P.ROOT / "skills"
    dest_root = Path.home() / ".agents" / "skills"
    if not dest_root.parent.exists():
        _out({"error": f"共享路径父目录不存在：{dest_root.parent}"})
        return 2
    plan = []
    for d in sorted(p for p in source.iterdir() if p.is_dir()):
        dest = dest_root / d.name
        plan.append({"skill": d.name, "dest": str(dest), "exists": dest.exists()})
    if args.dry_run:
        _out({"dry_run": True, "target": str(dest_root), "planned": plan})
        return 0
    created, skipped = [], []
    for item in plan:
        dest = Path(item["dest"])
        if dest.exists():
            skipped.append(item["skill"])
            continue
        shutil.copytree(source / item["skill"], dest)
        created.append(item["skill"])
    _out({"target": str(dest_root), "created": created, "skipped_existing": skipped})
    return 0


# ---------------------------------------------------------------- 数据

def cmd_collect(args) -> int:
    from expoflow import pipeline as PL
    from expoflow import sources as SRC
    pid = args.project
    if args.url:
        res = PL.collect_urls(pid, [args.url], mode=args.mode)
        _out(res)
        return 0 if res["succeeded"] else 1

    pdir = P.project_dir(pid)
    proj = P.read_json(pdir / "project.json", default={}) or {}
    city = proj.get("city") or ""
    picked = SRC.by_region(city) if city else []
    if not picked:
        _out({"error": f"城市 {city!r} 未登记数据源。可用：{sorted({s.region for s in SRC.all_sources()})}",
              "hint": "在 core/expoflow/sources.py 登记该城市官方入口后再采集，避免跨城混用数据。"})
        return 3
    res = PL.collect(pid, picked, mode=args.mode)
    _out({"attempted": res["attempted"], "succeeded": res["succeeded"],
          "backends_used": res["backends_used"],
          "mode": res["mode"]})
    return 0 if res["succeeded"] else 1


def cmd_ledger(args) -> int:
    from expoflow import data as E
    ledger = E.Ledger(args.project)
    _out({"stats": ledger.stats(), "rows": ledger.all()})
    return 0


def cmd_missing(args) -> int:
    from expoflow import pipeline as PL
    from expoflow import stages as ST
    expected = args.metrics.split(",") if args.metrics else ST.CITY_EXPECTED
    _out(PL.compute_missing(args.project, expected))
    return 0


def cmd_ingest(args) -> int:
    """把用户提供的资料结构化后写入台账（离线模式主要入口）。"""
    from expoflow import data as E
    from expoflow import pipeline as PL
    rows = json.loads(Path(args.file).read_text(encoding="utf-8"))
    ledger = E.Ledger(args.project)
    pdir = P.project_dir(args.project)
    proj = P.read_json(pdir / "project.json", default={}) or {}
    res = PL.ingest_documents(args.project, proj.get("city") or "", ledger,
                              rows if isinstance(rows, list) else rows.get("documents", []))
    _out(res)
    return 0


# ---------------------------------------------------------------- 主解析

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="expoflow",
        description="ExpoFlow —— 跨 Agent 的展会策划工作流（核心 CLI）",
    )
    p.add_argument("--home", default=None,
                   help="工作区根目录（默认自动探测，可用 EXPOFLOW_HOME 覆盖）")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor", help="环境与依赖自检").set_defaults(func=cmd_doctor)
    sub.add_parser("capabilities", help="检索能力检测").set_defaults(func=cmd_capabilities)

    pn = sub.add_parser("new", help="新建项目")
    pn.add_argument("city")
    pn.add_argument("mall")
    pn.add_argument("--seq", default=None)
    pn.add_argument("--real", action="store_true", help="标记为真实项目（默认模拟）")
    pn.set_defaults(func=cmd_new)

    sub.add_parser("list", help="列出项目").set_defaults(func=cmd_list)

    pa = sub.add_parser("auto", help="执行完整工作流")
    pa.add_argument("project")
    pa.add_argument("--stages", default=None, help="逗号分隔阶段列表")
    pa.add_argument("--force", action="store_true")
    pa.set_defaults(func=cmd_auto)

    pr = sub.add_parser("resume", help="断点续跑")
    pr.add_argument("project")
    pr.set_defaults(func=cmd_resume)

    ps = sub.add_parser("stage", help="单阶段执行/重跑")
    ps.add_argument("stage")
    ps.add_argument("project")
    ps.add_argument("--force", action="store_true")
    ps.set_defaults(func=cmd_stage)

    pst = sub.add_parser("status", help="项目状态")
    pst.add_argument("project")
    pst.set_defaults(func=cmd_status)

    pl = sub.add_parser("log", help="执行日志")
    pl.add_argument("project")
    pl.add_argument("-n", type=int, default=50)
    pl.set_defaults(func=cmd_log)

    pap = sub.add_parser("approve", help="通过人工闸门")
    pap.add_argument("project")
    pap.add_argument("--note", required=True)
    pap.add_argument("--by", default="user")
    pap.set_defaults(func=cmd_approve)

    prej = sub.add_parser("reject", help="驳回人工闸门")
    prej.add_argument("project")
    prej.add_argument("--note", required=True)
    prej.add_argument("--by", default="user")
    prej.set_defaults(func=cmd_reject)

    pres = sub.add_parser("reset", help="重置阶段及下游")
    pres.add_argument("stage")
    pres.add_argument("project")
    pres.set_defaults(func=cmd_reset)

    pc = sub.add_parser("collect", help="采集数据")
    pc.add_argument("project")
    pc.add_argument("--url", default=None)
    pc.add_argument("--mode", default=None, choices=["offline", "basic", "enhanced"])
    pc.set_defaults(func=cmd_collect)

    pled = sub.add_parser("ledger", help="查看数据台账")
    pled.add_argument("project")
    pled.set_defaults(func=cmd_ledger)

    pm = sub.add_parser("missing", help="查看缺失指标")
    pm.add_argument("project")
    pm.add_argument("--metrics", default=None)
    pm.set_defaults(func=cmd_missing)

    pi = sub.add_parser("ingest", help="导入用户提供的数据（离线模式）")
    pi.add_argument("project")
    pi.add_argument("--file", required=True, help="JSON 文件，数组或 {documents:[...]}")
    pi.set_defaults(func=cmd_ingest)

    prs = sub.add_parser("research", help="检索能力")
    rs = prs.add_subparsers(dest="rsub", required=True)
    rs.add_parser("probe", help="探测可用后端").set_defaults(func=cmd_research_probe)

    rf = rs.add_parser("fetch", help="抓取单个 URL")
    rf.add_argument("url")
    rf.add_argument("--extract", default="text", choices=["text", "links", "meta", "table"])
    rf.add_argument("--mode", default=None, choices=["offline", "basic", "enhanced"])
    rf.add_argument("--backend", default=None, help="指定后端，逗号分隔")
    rf.add_argument("--timeout", type=int, default=45000)
    rf.add_argument("--chars", type=int, default=800)
    rf.add_argument("--full", action="store_true")
    rf.set_defaults(func=cmd_research_fetch)
    rs.add_parser("offline", help="列出本地资料").set_defaults(func=cmd_research_offline)

    # Agent 适配
    pag = sub.add_parser("agents", help="Agent 兼容性")
    asub = pag.add_subparsers(dest="asub", required=True)
    asub.add_parser("detect", help="探测六款 Agent").set_defaults(func=cmd_agents_detect)
    asub.add_parser("matrix", help="生成兼容矩阵").set_defaults(func=cmd_agents_matrix)

    ai = asub.add_parser("install", help="安装 Skills 到指定 Agent")
    ai.add_argument("--agent", required=True)
    ai.add_argument("--target", default=None)
    ai.add_argument("--dry-run", action="store_true")
    ai.set_defaults(func=cmd_agents_install)

    au = asub.add_parser("uninstall", help="从指定 Agent 移除")
    au.add_argument("--agent", required=True)
    au.add_argument("--skills", default=None)
    au.add_argument("--dry-run", action="store_true")
    au.set_defaults(func=cmd_agents_uninstall)

    ash = asub.add_parser("shared", help="安装到共享路径 ~/.agents/skills")
    ash.add_argument("--dry-run", action="store_true")
    ash.set_defaults(func=cmd_agents_shared)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if getattr(args, "home", None):
        P.set_root(args.home)
    try:
        return args.func(args)
    except FileNotFoundError as exc:
        P.fail(str(exc), 2)
        return 2
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        import traceback
        print(f"[ERROR] {type(exc).__name__}: {exc}", file=sys.stderr)
        if "--debug" in (argv or sys.argv):
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
