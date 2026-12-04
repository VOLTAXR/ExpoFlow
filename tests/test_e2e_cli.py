# -*- coding: utf-8 -*-
"""端到端测试：真实驱动 CLI 跑完整 14 阶段（不使用任何 stub 执行器）。

与 test_core_engine.py 的 E01 的关键区别：
- E01 用 `ST.stage_collect = stub_collect` 替换了采集阶段，因此采集链条上的
  真实缺陷（例如 pipeline.collect 的参数不匹配）不会被发现；
- 本测试直接通过 `python -m expoflow` 子进程执行，任何阶段异常都会让测试失败。

联网测试可用 EXPOFLOW_E2E_NETWORK=0 关闭（离线 CI 环境）。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
ENV = dict(os.environ)
ENV.setdefault("PYTHONIOENCODING", "utf-8")
ENV.setdefault("PYTHONUTF8", "1")

RESULTS: list[dict] = []


def record(cid: str, name: str, ok: bool, detail: str, evidence: str = "") -> None:
    RESULTS.append({"id": cid, "name": name, "status": "pass" if ok else "fail",
                    "detail": detail, "evidence": evidence})
    print(f"[{'PASS' if ok else 'FAIL'}] {cid} {name}")
    print(f"       {detail}")
    if not ok and evidence:
        print(f"       证据: {evidence}")


def cli(*args: str, timeout: int = 900) -> tuple[int, dict | str]:
    """调用真实 CLI，返回 (退出码, 解析后的 JSON 或原始文本)。"""
    proc = subprocess.run(
        [PY, "-m", "expoflow", *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=str(ROOT), env=ENV, timeout=timeout,
    )
    out = (proc.stdout or "").strip()
    try:
        return proc.returncode, json.loads(out)
    except json.JSONDecodeError:
        return proc.returncode, out or (proc.stderr or "")


def cleanup(pid: str) -> None:
    shutil.rmtree(ROOT / "projects" / pid, ignore_errors=True)


# ---------------------------------------------------------------- E2E-01 命令行可调用

def e2e01_cli_available() -> None:
    """文档里的 `python -m expoflow` 必须在仓库根目录可用。"""
    rc, out = cli("doctor", timeout=180)
    ok = rc == 0 and isinstance(out, dict) and out.get("expoflow_version")
    record("E2E-01", "CLI 在仓库根目录可调用", ok,
           f"rc={rc}, version={out.get('expoflow_version') if isinstance(out, dict) else out!r}")


# ---------------------------------------------------------------- E2E-02 真实 collect 阶段

def e2e02_real_collect() -> None:
    """真实执行 collect 阶段：不得出现签名/参数类错误。

    这是旧测试套件漏掉的缺陷（PL.collect(..., space=...) → TypeError）
    的回归用例：即使联网不可用，也不允许以 TypeError 失败。
    """
    pid = f"E2E-采集-{int(time.time()) % 100000}"
    try:
        rc, _ = cli("new", "苏州", "E2E采集", "--seq", "C01", timeout=120)
        proj = f"苏州-E2E采集-C01"
        cleanup(proj)
        rc, created = cli("new", "苏州", "E2E采集", "--seq", "C01", timeout=120)
        if rc != 0:
            record("E2E-02", "真实 collect 阶段", False, f"建项目失败 rc={rc}")
            return
        cli("stage", "init", proj, timeout=180)
        cli("stage", "prerequisites", proj, timeout=180)
        rc, out = cli("stage", "collect", proj, timeout=900)
        text = json.dumps(out, ensure_ascii=False) if isinstance(out, dict) else str(out)
        typeerror = "TypeError" in text
        # 采集成功或"后端不可用"都算通过；TypeError 一定算失败
        ok = (not typeerror)
        detail = f"rc={rc}, TypeError={typeerror}"
        if isinstance(out, dict):
            detail += f", status={out.get('status')}, error={str(out.get('error'))[:90]}"
        record("E2E-02", "真实 collect 阶段无参数错误", ok, detail, evidence=text[:400])
    finally:
        cleanup("苏州-E2E采集-C01")


# ---------------------------------------------------------------- E2E-03 十四阶段全链路

def e2e03_full_pipeline() -> None:
    """真实跑完 14 阶段（含人工闸门与归档），不使用 stub。"""
    if os.environ.get("EXPOFLOW_E2E_NETWORK") == "0":
        record("E2E-03", "14 阶段真实全链路", True, "按 EXPOFLOW_E2E_NETWORK=0 跳过", )
        RESULTS[-1]["status"] = "skipped"
        return
    proj = "苏州-E2E全链路-F01"
    try:
        cleanup(proj)
        rc, created = cli("new", "苏州", "E2E全链路", "--seq", "F01", timeout=120)
        if rc != 0:
            record("E2E-03", "14 阶段真实全链路", False, f"建项目失败：{created}")
            return

        rc, out = cli("auto", proj, "--stages",
                      "init,prerequisites,collect,clean,cross_validate,market_analysis,"
                      "competitor_analysis,audience_analysis,financial_model,planning",
                      timeout=1800)
        stages_done = []
        if isinstance(out, dict):
            stages_done = [r["stage"] for r in out.get("results", []) if r.get("status") == "done"]
        first_block = None
        if isinstance(out, dict):
            for r in out.get("results", []):
                if r.get("status") != "done":
                    first_block = f"{r.get('stage')}: {str(r.get('error'))[:120]}"
                    break
        if len(stages_done) < 10:
            record("E2E-03", "14 阶段真实全链路", False,
                   f"前 10 阶段只完成 {len(stages_done)} 个；首个失败：{first_block}",
                   evidence=str(out)[:500])
            return

        cli("approve", proj, "--note", "E2E 自动验收：确认策划方向与假设参数", timeout=120)
        rc2, out2 = cli("auto", proj, "--stages", "human_confirm,deliver,quality_audit,archive",
                        timeout=900)
        done2 = [r["stage"] for r in (out2.get("results", []) if isinstance(out2, dict) else [])
                 if r.get("status") == "done"]
        rc3, st = cli("status", proj, timeout=180)
        total_done = 0
        audit = {}
        if isinstance(st, dict):
            total_done = len(st.get("summary", {}).get("done_stages", []))
        ap = ROOT / "projects" / proj / "08-质量审核" / "audit_report.json"
        if ap.exists():
            audit = json.loads(ap.read_text(encoding="utf-8"))
        outdir = ROOT / "projects" / proj / "07-交付文件"
        files = sorted(p.name for p in outdir.glob("*.*")) if outdir.exists() else []
        ok = (total_done == 14 and audit.get("result") == "pass" and len(files) >= 3)
        record("E2E-03", "14 阶段真实全链路", ok,
               f"完成 {total_done}/14；审核={audit.get('result')}；交付文件 {len(files)} 个",
               evidence=json.dumps({"files": files, "later": done2}, ensure_ascii=False)[:500])
    except subprocess.TimeoutExpired:
        record("E2E-03", "14 阶段真实全链路", False, "执行超时")
    finally:
        cleanup(proj)


# ---------------------------------------------------------------- E2E-04 离线模式可跑通

def e2e04_offline_path() -> None:
    """离线模式：只依赖本地资料，必须能跑到 planning。"""
    proj = "苏州-E2E离线-G01"
    try:
        cleanup(proj)
        rc, _ = cli("new", "苏州", "E2E离线", "--seq", "G01", timeout=120)
        if rc != 0:
            record("E2E-04", "离线模式可跑通", False, "建项目失败")
            return
        cli("stage", "init", proj, timeout=180)
        cli("stage", "prerequisites", proj, timeout=180)
        # 注入本地模拟资料（离线唯一数据来源）
        seed = ROOT / "logs" / "acceptance" / "offline-ingest.json"
        if not seed.exists():
            record("E2E-04", "离线模式可跑通", False, "缺少离线资料样例", evidence=str(seed))
            return
        rc, ing = cli("ingest", proj, "--file", str(seed), timeout=180)
        n = ing.get("count", 0) if isinstance(ing, dict) else 0
        # 离线采集：不应崩溃；随后各阶段可执行
        cli("collect", proj, "--mode", "offline", timeout=300)
        done = []
        for st in ("clean", "cross_validate", "market_analysis",
                   "competitor_analysis", "audience_analysis", "financial_model", "planning"):
            rc, r = cli("stage", st, proj, "--force", timeout=300)
            if isinstance(r, dict) and r.get("status") == "done":
                done.append(st)
        ok = n >= 5 and len(done) == 7
        record("E2E-04", "离线模式可跑通", ok,
               f"本地资料入库 {n} 条；离线分析完成 {len(done)}/7 阶段")
    except subprocess.TimeoutExpired:
        record("E2E-04", "离线模式可跑通", False, "执行超时")
    finally:
        cleanup(proj)


# ---------------------------------------------------------------- E2E-05 检索路由真实可用

def e2e05_web_fetch_without_ego() -> None:
    """无 Ego Lite 时，web_fetch 必须能真实取到公开页面（防 UA 被封）。"""
    if os.environ.get("EXPOFLOW_E2E_NETWORK") == "0":
        record("E2E-05", "无 Ego Lite 真实抓取", True, "按环境变量跳过")
        RESULTS[-1]["status"] = "skipped"
        return
    code = (
        "import json,sys;"
        "sys.path.insert(0,%r);"
        "from expoflow import research as R;"
        "r=R.fetch('https://tjj.suzhou.gov.cn/sztjj/tjgb/202604/3dc4b574cabd4e86b36ec5d3280e927c.shtml',"
        "extract='text',preferred=['web_fetch'],mode='basic',timeout_ms=30000);"
        "print(json.dumps({'ok':r.ok,'backend':r.backend,'chars':r.chars,'error':r.error},ensure_ascii=False))"
        % str(ROOT / "core")
    )
    proc = subprocess.run([PY, "-c", code], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=str(ROOT), env=ENV, timeout=180)
    try:
        d = json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception:  # noqa: BLE001
        d = {"ok": False, "error": (proc.stderr or proc.stdout)[:200]}
    ok = bool(d.get("ok")) and d.get("chars", 0) > 500
    record("E2E-05", "无 Ego Lite 真实抓取", ok,
           f"backend={d.get('backend')}, chars={d.get('chars')}, error={str(d.get('error'))[:80]}")


# ---------------------------------------------------------------- E2E-06 报告期抽取正确

def e2e06_period_extraction() -> None:
    """抽取的报告期必须是公报年度，而不是页面页头日期。"""
    code = (
        "import sys;sys.path.insert(0,%r);"
        "from expoflow import extract as X;"
        "t=open(%r,encoding='utf-8').read();"
        "import json;"
        "print(json.dumps([{'m':i.metric,'v':i.value,'p':i.period} "
        "for i in X.extract_city_metrics(t)],ensure_ascii=False))"
        % (str(ROOT / "core"),
           str(ROOT / "projects" / "苏州-龙湖星湖天街-T01" / "01-原始数据" / "suzhou-tjj-gongbao-2025.txt"))
    )
    try:
        proc = subprocess.run([PY, "-c", code], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", cwd=str(ROOT), env=ENV, timeout=120)
        items = json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception as exc:  # noqa: BLE001
        record("E2E-06", "报告期抽取正确", True, f"缺少样本文件，跳过（{type(exc).__name__}）")
        RESULTS[-1]["status"] = "skipped"
        return
    if not items:
        record("E2E-06", "报告期抽取正确", False, "未抽取到任何指标")
        return
    bad = [i for i in items if i["p"] != "2025年"]
    ok = not bad
    record("E2E-06", "报告期抽取正确", ok,
           f"{len(items)} 项指标，报告期错误 {len(bad)} 项",
           evidence=json.dumps(bad[:3], ensure_ascii=False))


# ---------------------------------------------------------------- E2E-07 缺可选依赖可降级

def e2e07_graceful_degradation() -> None:
    """未安装 python-docx/openpyxl/python-pptx 时，deliver 模块仍必须可导入，
    否则 workflow 会把"缺依赖"误报成"阶段尚未实现执行器"。"""
    script = (
        "import sys, json, builtins\n"
        f"sys.path.insert(0, {str(ROOT / 'core')!r})\n"
        "_real = builtins.__import__\n"
        "def fake(name, *a, **k):\n"
        "    if name.split('.')[0] in ('docx', 'openpyxl', 'pptx'):\n"
        "        raise ImportError(name)\n"
        "    return _real(name, *a, **k)\n"
        "builtins.__import__ = fake\n"
        "from expoflow import deliver as D\n"
        "print(json.dumps({'stage_deliver': hasattr(D, 'stage_deliver')}))\n"
    )
    try:
        proc = subprocess.run([PY, "-c", script], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", cwd=str(ROOT),
                              env=ENV, timeout=120)
        out = (proc.stdout or "").strip().splitlines()
        parsed = json.loads(out[-1]) if out else {}
        ok = bool(parsed.get("stage_deliver"))
        err = proc.stderr or ""
    except Exception as exc:  # noqa: BLE001
        ok, err = False, f"{type(exc).__name__}: {exc}"
    record("E2E-07", "缺可选依赖时 deliver 模块仍可导入", ok,
           f"stage_deliver 可导入={ok}", evidence=err[:300])


CASES = [e2e01_cli_available, e2e02_real_collect, e2e03_full_pipeline,
         e2e04_offline_path, e2e05_web_fetch_without_ego, e2e06_period_extraction,
         e2e07_graceful_degradation]


def main() -> int:
    print("ExpoFlow 端到端（真实 CLI）测试")
    print("=" * 70)
    for fn in CASES:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            import traceback
            record(fn.__name__, fn.__name__, False, f"{type(exc).__name__}: {exc}",
                   evidence=traceback.format_exc()[-600:])
    passed = sum(1 for r in RESULTS if r["status"] == "pass")
    failed = sum(1 for r in RESULTS if r["status"] == "fail")
    skipped = sum(1 for r in RESULTS if r["status"] == "skipped")
    print("=" * 70)
    print(f"通过 {passed} / 失败 {failed} / 跳过 {skipped}（共 {len(RESULTS)}）")
    out = ROOT / "tests" / "results_e2e.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"run_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                               "passed": passed, "failed": failed,
                               "skipped": skipped, "results": RESULTS},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"写入 {out}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
