# -*- coding: utf-8 -*-
"""核心引擎端到端测试：不依赖任何 Agent，纯 Python 驱动 14 阶段。

验证 ExpoFlow 的核心承诺：一套核心代码，任何 Agent 都能运行。
本测试用 stub 数据源避免网络依赖，但走真实工作流引擎与真实渲染器。
"""
from __future__ import annotations

import json
import shutil
import sys
import time
import traceback
from pathlib import Path

_BOOT = Path(__file__).resolve().parents[1]
if str(_BOOT) not in sys.path:
    sys.path.insert(0, str(_BOOT))
import _bootstrap  # noqa: E402,F401  统一 ROOT 与编码
ROOT = _bootstrap.ROOT

import expoflow as ef
from expoflow import data as E
from expoflow import paths as P
from expoflow import workflow as W

RESULTS: list[dict] = []


def record(cid: str, name: str, ok: bool, detail: str, evidence: str = "") -> None:
    RESULTS.append({"id": cid, "name": name, "status": "pass" if ok else "fail",
                    "detail": detail, "evidence": evidence})
    print(f"[{'PASS' if ok else 'FAIL'}] {cid} {name}")
    print(f"       {detail}")


def _new_project(tag: str) -> str:
    pid = P.make_project_id("苏州", f"端到端{tag}", "E" + str(int(time.time()))[-6:])
    pdir = P.projects_root() / pid
    for sub in P.PROJECT_SUBDIRS:
        (pdir / sub).mkdir(parents=True, exist_ok=True)
    P.write_json(pdir / "project.json", {
        "schema": "expoflow.project/1.0",
        "project_id": pid, "city": "苏州", "mall": f"端到端{tag}",
        "simulated": True, "created_at": P.now_iso(),
        "budget": None, "robot_list": [], "model_overrides": {},
    })
    E.Ledger(pid)
    return pid


# ---------------------------------------------------------------- E01 全流程

def e01_full_pipeline() -> None:
    """完整 14 阶段，采集阶段用 stub 避免网络。"""
    pid = _new_project("全流程")
    pdir = P.projects_root() / pid
    try:
        wf = W.Workflow(pid)
        wf.max_retry = 2
        wf.backoff = 0

        # 用 stub 数据源：直接写入结构化数据，模拟已采集
        def stub_collect(project_id: str, ctx: dict) -> dict:
            ledger = E.Ledger(project_id)
            rows = [
                dict(metric="年末常住人口", metric_key="population", value=1304.77,
                     unit="万人", period="2025年", caliber="常住人口口径",
                     src="苏州市统计局-2025年统计公报",
                     url="https://tjj.suzhou.gov.cn/sztjj/tjgb/202604/3dc4b574cabd4e86b36ec5d3280e927c.shtml",
                     excerpt="常住人口1304.77万人"),
                dict(metric="地区生产总值", metric_key="gdp", value=27695.1,
                     unit="亿元", period="2025年", caliber="当年价格，初步核算",
                     src="苏州市统计局-2025年统计公报",
                     url="https://tjj.suzhou.gov.cn/sztjj/tjgb/202604/3dc4b574cabd4e86b36ec5d3280e927c.shtml",
                     excerpt="全年实现地区生产总值27695.1亿元"),
                dict(metric="居民人均可支配收入", metric_key="urban_income", value=90125.0,
                     unit="元", period="2025年", caliber="城镇居民口径",
                     src="苏州市统计局-2025年统计公报",
                     url="https://tjj.suzhou.gov.cn/sztjj/tjgb/202604/3dc4b574cabd4e86b36ec5d3280e927c.shtml",
                     excerpt="城镇居民人均可支配收入90125元"),
            ]
            for r in rows:
                ledger.add(E.Datum(
                    data_id="", metric=r["metric"], value=r["value"], unit=r["unit"],
                    region="苏州市", period=r["period"], source_name=r["src"],
                    source_url=r["url"], publish_date="2026-04-30",
                    collected_at=P.today(), caliber=r["caliber"],
                    category="official_statistics", verify_status="official_confirmed",
                    excerpt=r["excerpt"], metric_key=r["metric_key"],
                ))
            P.write_json(pdir / "01-原始数据" / "collect_log.json",
                         {"collected_at": P.now_iso(), "attempted": len(rows),
                          "succeeded": len(rows), "results": []})
            return {"summary": {"stub": True, "rows": len(rows)}}

        import expoflow.stages as ST
        ST.stage_collect = stub_collect

        # 顺序跑 14 阶段
        order = ["init", "prerequisites", "collect", "clean", "cross_validate",
                 "market_analysis", "competitor_analysis", "audience_analysis",
                 "financial_model", "planning"]
        for st in order:
            r = wf.run_stage(st, force=True)
            if r.get("status") != "done":
                record("E01", "核心引擎全流程", False,
                       f"阶段 {st} 失败：{r.get('error')}",
                       evidence=json.dumps(r, ensure_ascii=False)[:600])
                return

        # 人工闸门
        st = W.load_status(pid)
        st["human_gate"] = {"approved": True, "approved_at": P.now_iso(),
                            "by": "test", "note": "端到端测试"}
        W.save_status(pid, st)

        for st_name in ["human_confirm", "deliver", "quality_audit", "archive"]:
            r = wf.run_stage(st_name, force=True)
            if r.get("status") != "done":
                record("E01", "核心引擎全流程", False,
                       f"阶段 {st_name} 失败：{r.get('error')}",
                       evidence=json.dumps(r, ensure_ascii=False)[:800])
                return

        summary = wf.summary()
        files = list((pdir / "07-交付文件").glob("*.*"))
        audit = P.read_json(pdir / "08-质量审核" / "audit_report.json", {}) or {}
        ok = (len(summary["done_stages"]) == 14
              and len(files) >= 4
              and audit.get("result") == "pass")
        record("E01", "核心引擎全流程（14 阶段）", ok,
               f"完成 {len(summary['done_stages'])}/14 阶段；"
               f"交付文件 {len(files)} 个；审核={audit.get('result')}",
               evidence=json.dumps([f.name for f in files], ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001
        record("E01", "核心引擎全流程", False, f"{type(exc).__name__}: {exc}",
               evidence=traceback.format_exc()[-900:])
    finally:
        shutil.rmtree(pdir, ignore_errors=True)


# ---------------------------------------------------------------- E02 无 Pi 依赖

def e02_no_pi_dependency() -> None:
    """核心包不得导入任何 Pi 专属模块。"""
    try:
        bad = []
        core_dir = P.ROOT / "core" / "expoflow"
        patterns = ["@earendil-works", "pi.registerTool", "pi.registerCommand",
                    "ctx.ui.", "import pi\n", "from pi import",
                    "pi-coding-agent"]
        for f in core_dir.rglob("*.py"):
            text = f.read_text(encoding="utf-8")
            for pat in patterns:
                if pat in text:
                    for i, line in enumerate(text.splitlines(), 1):
                        if pat.rstrip("\n") in line:
                            bad.append(f"{f.relative_to(core_dir)}:{i}: {line.strip()[:70]}")
        ok = not bad
        record("E02", "核心无 Agent 专属依赖", ok,
               f"扫描 {len(list(core_dir.rglob('*.py')))} 个文件，违规 {len(bad)} 处",
               evidence=json.dumps(bad[:10], ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001
        record("E02", "核心无 Agent 专属依赖", False, f"{type(exc).__name__}: {exc}")


# ---------------------------------------------------------------- E03 路径可移植

def e03_portable_paths() -> None:
    """核心不得硬编码盘符。"""
    try:
        bad = []
        core_dir = P.ROOT / "core" / "expoflow"
        import re
        # 匹配 D:\ 或 C:\ 这类硬编码
        pat = re.compile(r'["\']([A-Za-z]:[\\/])')
        for f in core_dir.rglob("*.py"):
            for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                if pat.search(line) and "#" not in line.split(pat.search(line).group(1))[0][-3:]:
                    # 排除注释行
                    if line.strip().startswith("#"):
                        continue
                    bad.append(f"{f.relative_to(core_dir)}:{i}: {line.strip()[:80]}")
        ok = not bad
        record("E03", "核心路径可移植（无硬编码盘符）", ok,
               f"违规 {len(bad)} 处",
               evidence=json.dumps(bad[:8], ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001
        record("E03", "核心路径可移植", False, f"{type(exc).__name__}: {exc}")


# ---------------------------------------------------------------- E04 自定义根目录

def e04_custom_home() -> None:
    """验证 --home / EXPOFLOW_HOME 能切换根目录。"""
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="expoflow-home-", dir=str(P.ROOT / "logs")))
    try:
        old = P.ROOT
        P.set_root(tmp)
        (tmp / "config").mkdir(parents=True, exist_ok=True)
        P.write_json(tmp / "config" / "expoflow.json", {"version": "test"})
        ok_root = P.ROOT == tmp.resolve()
        # 写入保护生效
        blocked = False
        try:
            P.write_text(Path(r"C:\Windows\expoflow_should_fail.txt"), "x")
        except P.OutsideWorkspaceError:
            blocked = True
        except (PermissionError, OSError):
            blocked = True
        P.set_root(old)
        record("E04", "自定义工作目录与写入保护", ok_root and blocked,
               f"根目录切换={ok_root}；外部写入被拦截={blocked}")
    finally:
        P.set_root(P.ROOT)
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- E05 渲染器可降级

def e05_render_degradation() -> None:
    """缺某个渲染库时，其它格式不受影响（通过 available() 真实反映）。"""
    try:
        from expoflow import render
        avail = render.available()
        missing = render.missing_packages()
        # 逻辑一致性：available 为 False 的必须有对应缺失包
        consistent = all(
            (avail[k] is True) or (pkg in missing)
            for k, pkg in (("docx", "python-docx"), ("xlsx", "openpyxl"), ("pptx", "python-pptx"))
        )
        record("E05", "渲染器按需可用（最小依赖）", consistent,
               f"可用={avail}；缺失={missing}")
    except Exception as exc:  # noqa: BLE001
        record("E05", "渲染器按需可用", False, f"{type(exc).__name__}: {exc}")


# ---------------------------------------------------------------- E06 配置覆盖

def e06_config_override() -> None:
    """配置文件能覆盖默认值。"""
    try:
        from expoflow import paths as PP
        PP.reload_config()
        default_max = PP.conf("workflow.max_retry")
        # 默认来自内置或配置文件
        ok = isinstance(default_max, int) and default_max >= 1
        scenarios = PP.conf("scenarios", {})
        has_three = all(k in scenarios for k in ("conservative", "base", "optimistic"))
        record("E06", "配置可覆盖与三情景定义", ok and has_three,
               f"max_retry={default_max}；情景={list(scenarios)}")
    except Exception as exc:  # noqa: BLE001
        record("E06", "配置可覆盖", False, f"{type(exc).__name__}: {exc}")


CASES = [e01_full_pipeline, e02_no_pi_dependency, e03_portable_paths,
         e04_custom_home, e05_render_degradation, e06_config_override]


def main() -> int:
    print("ExpoFlow 核心引擎端到端测试")
    print("=" * 70)
    for fn in CASES:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            record(fn.__name__, fn.__name__, False,
                   f"{type(exc).__name__}: {exc}",
                   evidence=traceback.format_exc()[-600:])
    passed = sum(1 for r in RESULTS if r["status"] == "pass")
    failed = len(RESULTS) - passed
    print("=" * 70)
    print(f"通过 {passed} / 失败 {failed}（共 {len(RESULTS)}）")
    out = ROOT / "tests" / "results_core.json"
    P.write_json(out, {"run_at": P.now_iso(), "passed": passed,
                       "failed": failed, "results": RESULTS})
    print(f"写入 {out}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
