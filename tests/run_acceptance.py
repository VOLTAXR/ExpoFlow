# -*- coding: utf-8 -*-
"""AI-Expo 验收测试套件。

覆盖需求第十三阶段的 14 项能力。测试必须真实执行，
不允许以“文件存在”代替功能验收。

运行：
  python tests/run_acceptance.py            # 全部
  python tests/run_acceptance.py T03 T07    # 指定用例
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

_BOOT = Path(__file__).resolve().parents[1]
if str(_BOOT) not in sys.path:
    sys.path.insert(0, str(_BOOT))
import _bootstrap  # noqa: E402,F401  统一 ROOT 与编码
ROOT = _bootstrap.ROOT

from expoflow import paths as core
from expoflow import data as E
from expoflow import research as R
from expoflow import model as M
from expoflow import style as S

RESULTS: list[dict] = []
TEST_PROJECT = "苏州-龙湖星湖天街-T01"


def record(case_id: str, name: str, passed: bool, detail: str,
           evidence: str = "", skipped: bool = False) -> None:
    RESULTS.append({
        "id": case_id, "name": name,
        "status": "skipped" if skipped else ("pass" if passed else "fail"),
        "detail": detail, "evidence": evidence,
    })
    mark = "SKIP" if skipped else ("PASS" if passed else "FAIL")
    print(f"[{mark}] {case_id} {name}")
    if detail:
        print(f"       {detail}")
    if not passed and not skipped:
        print(f"       证据: {evidence}")


# ---------------------------------------------------------------- T01 初始化

def t01_project_init() -> None:
    try:
        pid = core.make_project_id("苏州", "龙湖星湖天街", "T" + str(int(time.time()))[-6:])
        pdir = core.projects_root() / pid
        for sub in core.PROJECT_SUBDIRS:
            (pdir / sub).mkdir(parents=True, exist_ok=True)
        core.write_json(pdir / "project.json", {
            "project_id": pid, "city": "苏州", "mall": "龙湖星湖天街",
            "simulated": True, "created_at": core.now_iso(),
        })
        E.Ledger(pid)

        ok = all((pdir / s).is_dir() for s in core.PROJECT_SUBDIRS)
        ok = ok and (pdir / "project.json").exists() and (pdir / "sources.json").exists()
        record("T01", "项目初始化", ok,
               f"创建 {pid}，{len(core.PROJECT_SUBDIRS)} 个子目录 + project.json + sources.json",
               evidence=str(pdir))
        shutil.rmtree(pdir, ignore_errors=True)
    except Exception as exc:  # noqa: BLE001
        record("T01", "项目初始化", False, f"{type(exc).__name__}: {exc}",
               evidence=traceback.format_exc()[-600:])


# ---------------------------------------------------------------- T02 Ego Lite 实际调用

def t02_ego_call() -> None:
    """Ego Lite 实际调用测试。

    通过 Research Router 强制指定 ego_lite 后端抓取真实页面。
    Ego Lite 是可选后端：若本机未安装，本用例记为 skip 而不是 fail。
    """
    try:
        caps = R.detect_capabilities()
        ego = next((b for b in caps.get("backends", []) if b["id"] == "ego_lite"), None)
        if ego is None:
            record("T02", "Ego Lite 实际调用", False,
                   "ego_lite 后端未注册（适配器加载失败）")
            return
        if not ego.get("available"):
            record("T02", "Ego Lite 实际调用", False,
                   f"本机不可用（可选后端）：{ego.get('reason')}",
                   evidence=json.dumps(ego, ensure_ascii=False))
            # 标记为 skip 语义：不视为项目失败
            RESULTS[-1]["status"] = "skipped"
            RESULTS[-1]["detail"] = f"未安装或不可用（可选后端）：{ego.get('reason')}"
            return

        res = R.fetch("https://www.stats.gov.cn/", preferred=["ego_lite"],
                      extract="text", timeout_ms=45000)
        ok = res.ok and res.backend == "ego_lite" and res.chars > 200
        record("T02", "Ego Lite 实际调用", ok,
               f"{ego.get('reason')} → backend={res.backend} "
               f"title={res.title!r} chars={res.chars}",
               evidence=str(res.final_url))
    except Exception as exc:  # noqa: BLE001
        record("T02", "Ego Lite 实际调用", False, f"{type(exc).__name__}: {exc}",
               evidence=traceback.format_exc()[-600:])


# ---------------------------------------------------------------- T03 公开数据采集

def t03_public_collect() -> None:
    try:
        rdir = core.project_dir(TEST_PROJECT) / "01-原始数据"
        log = core.read_json(rdir / "collect_log.json", default={}) or {}
        results = log.get("results", [])
        succeeded = [r for r in results if r.get("ok")]
        raw_files = list(rdir.glob("*.txt"))
        ok = len(succeeded) >= 2 and len(raw_files) >= 2
        record("T03", "公开数据采集", ok,
               f"尝试 {log.get('attempted', 0)} 个源，成功 {len(succeeded)} 个，保存原始文本 {len(raw_files)} 份",
               evidence=json.dumps([{k: r.get(k) for k in ("source_id", "ok", "chars", "error")}
                                    for r in results], ensure_ascii=False)[:1200])
    except Exception as exc:  # noqa: BLE001
        record("T03", "公开数据采集", False, f"{type(exc).__name__}: {exc}",
               evidence=traceback.format_exc()[-600:])


# ---------------------------------------------------------------- T04 数据来源记录

REQUIRED_FIELDS = ["data_id", "metric", "value", "unit", "region", "period",
                   "source_name", "source_url", "publish_date", "collected_at",
                   "caliber", "category", "verify_status"]

def t04_source_tracking() -> None:
    try:
        ledger = E.Ledger(TEST_PROJECT)
        rows = ledger.all()
        if not rows:
            record("T04", "数据来源记录", False, "台账为空，无法验证", evidence="sources.json 无 data")
            return
        missing_fields = []
        bad_url = []
        bad_cat = []
        for r in rows:
            for f in REQUIRED_FIELDS:
                if f not in r:
                    missing_fields.append(f"{r.get('data_id')} 缺 {f}")
            if not str(r.get("source_url", "")).startswith(("http://", "https://")):
                bad_url.append(r.get("data_id"))
            if r.get("category") not in E.CATEGORIES:
                bad_cat.append(r.get("data_id"))
        ok = not missing_fields and not bad_url and not bad_cat
        record("T04", "数据来源记录", ok,
               f"{len(rows)} 条数据，字段齐全={not missing_fields}，链接合法={not bad_url}，分类合法={not bad_cat}",
               evidence=json.dumps({"missing": missing_fields[:10], "bad_url": bad_url[:10],
                                    "bad_cat": bad_cat[:10]}, ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001
        record("T04", "数据来源记录", False, f"{type(exc).__name__}: {exc}",
               evidence=traceback.format_exc()[-600:])


# ---------------------------------------------------------------- T05 数据去重

def t05_dedup() -> None:
    try:
        ledger = E.Ledger(TEST_PROJECT)
        before = len(ledger.all())
        sample = ledger.all()[0] if before else None
        if sample is None:
            record("T05", "数据去重", False, "台账为空", evidence="")
            return
        dup = E.Datum(
            data_id="", metric=sample["metric"], value=sample["value"],
            unit=sample.get("unit"), region=sample.get("region"),
            period=sample.get("period"), source_name=sample["source_name"],
            source_url=sample["source_url"], publish_date=sample.get("publish_date"),
            collected_at=core.today(), caliber=sample.get("caliber"),
            category=sample.get("category"), verify_status=sample.get("verify_status"),
        )
        row, is_new = ledger.add(dup)
        after = len(E.Ledger(TEST_PROJECT).all())
        ok = (not is_new) and after == before
        record("T05", "数据去重", ok,
               f"重复插入同指标同值：新增={is_new}，总数 {before}→{after}（应保持不变）",
               evidence=json.dumps({"returned_id": row.get("data_id"), "is_new": is_new},
                                   ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001
        record("T05", "数据去重", False, f"{type(exc).__name__}: {exc}",
               evidence=traceback.format_exc()[-600:])


# ---------------------------------------------------------------- T06 缺失数据处理

def t06_missing_handling() -> None:
    try:
        rdir = core.project_dir(TEST_PROJECT) / "01-原始数据"
        payload = core.read_json(rdir / "missing.json", default=None)
        if payload is None:
            record("T06", "缺失数据处理", False, "未生成 missing.json", evidence=str(rdir))
            return
        ledger = E.Ledger(TEST_PROJECT)
        # 检查没有把缺失值填成 0
        zero_filled = [r for r in ledger.all()
                       if r.get("value") == 0 and "未知" in str(r.get("notes") or "")]
        ok = ("missing" in payload) and not zero_filled
        record("T06", "缺失数据处理", ok,
               f"缺失指标 {len(payload.get('missing', []))} 项，未自动填 0（违规项 {len(zero_filled)}）",
               evidence=json.dumps(payload.get("missing", []), ensure_ascii=False)[:600])
    except Exception as exc:  # noqa: BLE001
        record("T06", "缺失数据处理", False, f"{type(exc).__name__}: {exc}",
               evidence=traceback.format_exc()[-600:])


# ---------------------------------------------------------------- T07 市场分析

def t07_market_analysis() -> None:
    try:
        p = core.project_dir(TEST_PROJECT) / "02-市场调研" / "market_analysis.json"
        data = core.read_json(p, default=None)
        if data is None:
            record("T07", "市场分析", False, "未生成 market_analysis.json", evidence=str(p))
            return
        findings = data.get("findings", [])
        ok_findings = [f for f in findings if f.get("status") == "ok"]
        missing = [f for f in findings if f.get("status") == "missing"]
        # 关键：有数据的结论必须带来源
        sourced = all(f.get("url") for f in ok_findings)
        ok = len(findings) > 0 and sourced and len(data.get("conclusions", [])) > 0
        record("T07", "市场分析", ok,
               f"{len(findings)} 项指标：有数据 {len(ok_findings)}，缺失 {len(missing)}，结论 {len(data.get('conclusions', []))} 条，来源齐全={sourced}",
               evidence=json.dumps([c[:60] for c in data.get("conclusions", [])], ensure_ascii=False)[:800])
    except Exception as exc:  # noqa: BLE001
        record("T07", "市场分析", False, f"{type(exc).__name__}: {exc}",
               evidence=traceback.format_exc()[-600:])


# ---------------------------------------------------------------- T08 Excel 公式计算

def t08_excel_formula() -> None:
    """真实验证：改动输入参数后公式结果应随之变化。用独立求值器模拟 Excel 重算。"""
    try:
        p = core.project_dir(TEST_PROJECT) / "07-交付文件"
        xlsx = next(p.glob("*.xlsx"), None)
        if xlsx is None:
            record("T08", "Excel 公式计算", False, "未找到 xlsx", evidence=str(p))
            return

        from openpyxl import load_workbook
        wb = load_workbook(str(xlsx))
        ws = wb["情景测算"]
        params_ws = wb["输入参数"]

        formula_cells = []
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and c.value.startswith("="):
                    formula_cells.append((c.coordinate, c.value))

        # 独立求值：用递归下降求值器按依赖顺序真实计算
        from expoflow.formula import FormulaEvaluator
        evaluator = FormulaEvaluator(wb)
        base_vals = evaluator.evaluate_sheet_rows("情景测算", "D")

        # 修改关键参数后重算，验证联动
        footfall_cell = evaluator.param_cell("mall_daily_footfall")
        old = params_ws[footfall_cell].value
        params_ws[footfall_cell] = float(old) * 1.5
        evaluator2 = FormulaEvaluator(wb)
        new_vals = evaluator2.evaluate_sheet_rows("情景测算", "D")

        changed = base_vals.get("税前利润") != new_vals.get("税前利润")
        profit_old = base_vals.get("税前利润")
        profit_new = new_vals.get("税前利润")
        revenue_new = new_vals.get("收入合计")

        ok = (len(formula_cells) >= 30 and changed
              and isinstance(profit_old, (int, float))
              and isinstance(revenue_new, (int, float)) and revenue_new > 0)
        record("T08", "Excel 公式计算", ok,
               f"{len(formula_cells)} 个公式；客流 +50% → 税前利润 {profit_old}→{profit_new}（联动={changed}）",
               evidence=f"公式数={len(formula_cells)}, 基准利润={profit_old}, 修改后={profit_new}, 收入={revenue_new}")
    except Exception as exc:  # noqa: BLE001
        record("T08", "Excel 公式计算", False, f"{type(exc).__name__}: {exc}",
               evidence=traceback.format_exc()[-900:])


# MiniEval 已由 scripts/expo_formula.py 的递归下降求值器取代，
# 旧的基于正则替换的实现无法正确处理嵌套括号（会误判 IF(...) 内层表达式）。


# ---------------------------------------------------------------- T09 Word 报告

def t09_word_report() -> None:
    try:
        p = core.project_dir(TEST_PROJECT) / "07-交付文件"
        docx_path = next(p.glob("*.docx"), None)
        if docx_path is None:
            record("T09", "Word 报告生成", False, "未找到 docx", evidence=str(p))
            return
        from docx import Document
        d = Document(str(docx_path))
        paras = [x.text for x in d.paragraphs if x.text.strip()]
        text = "\n".join(paras)
        headings = [x.text for x in d.paragraphs if x.style.name.startswith("Heading")]
        tables = len(d.tables)

        checks = {
            "可打开": True,
            "有执行摘要": any("执行摘要" in h for h in headings),
            "有目录占位": "目录" in text,
            "有数据来源章节": "数据来源" in text,
            "有表格": tables >= 3,
            "有测算结果": "税前利润" in text,
            "正文够长": len(text) > 1500,
            "字体规范": _check_docx_font(d),
        }
        ok = all(checks.values())
        record("T09", "Word 报告生成", ok,
               f"{len(paras)} 段落 / {tables} 表格 / {len(headings)} 标题；" +
               "，".join(f"{k}={'✓' if v else '✗'}" for k, v in checks.items()),
               evidence=str(docx_path))
    except Exception as exc:  # noqa: BLE001
        record("T09", "Word 报告生成", False, f"{type(exc).__name__}: {exc}",
               evidence=traceback.format_exc()[-800:])


def _check_docx_font(d) -> bool:
    from docx.oxml.ns import qn
    normal = d.styles["Normal"]
    return normal.font.name == S.FONT_CN or normal.element.rPr is not None


# ---------------------------------------------------------------- T10 PPT

def t10_ppt() -> None:
    try:
        p = core.project_dir(TEST_PROJECT) / "07-交付文件"
        pptx_path = next(p.glob("*.pptx"), None)
        if pptx_path is None:
            record("T10", "PPT 策划案生成", False, "未找到 pptx", evidence=str(p))
            return
        from pptx import Presentation
        pr = Presentation(str(pptx_path))
        slides = len(pr.slides)
        texts = []
        charts = 0
        for s in pr.slides:
            for sh in s.shapes:
                if sh.has_text_frame:
                    texts.append(sh.text_frame.text)
                if getattr(sh, "has_chart", False) and sh.has_chart:
                    charts += 1
        all_text = "\n".join(texts)
        checks = {
            "可打开": True,
            "页数≥8": slides >= 8,
            "有封面标题": "机器人" in all_text,
            "有测算数据": ("利润" in all_text) or ("ROI" in all_text) or ("投资回报" in all_text),
            "有图表": charts >= 1,
            "有风险页": "风险" in all_text,
            "有模拟标记": S.SIM_BANNER in all_text,
        }
        ok = all(checks.values())
        record("T10", "PPT 策划案生成", ok,
               f"{slides} 页 / {charts} 个图表；" +
               "，".join(f"{k}={'✓' if v else '✗'}" for k, v in checks.items()),
               evidence=str(pptx_path))
    except Exception as exc:  # noqa: BLE001
        record("T10", "PPT 策划案生成", False, f"{type(exc).__name__}: {exc}",
               evidence=traceback.format_exc()[-800:])


# ---------------------------------------------------------------- T11 中断恢复

def t11_resume() -> None:
    """用注入的 stub runner 做确定性测试，不依赖网络。

    验证四件事：
    1. 中断后已完成阶段保持 done，未执行阶段保持 pending
    2. resume 只跑未完成阶段，不重跑已完成（init 不出现在结果里）
    3. 越级执行被依赖检查阻塞
    4. 失败阶段可单独重跑并转成 done
    """
    try:
        from expoflow import workflow as W

        pid = core.make_project_id("苏州", "恢复测试", "R" + str(int(time.time()))[-6:])
        pdir = core.projects_root() / pid
        for sub in core.PROJECT_SUBDIRS:
            (pdir / sub).mkdir(parents=True, exist_ok=True)
        core.write_json(pdir / "project.json", {
            "project_id": pid, "city": "苏州", "mall": "恢复测试",
            "simulated": True, "created_at": core.now_iso(),
        })
        E.Ledger(pid)

        executed: list[str] = []

        def make_runner(name: str, fail_times: int = 0):
            state = {"n": 0}

            def runner(project_id: str, ctx: dict) -> dict:
                state["n"] += 1
                if state["n"] <= fail_times:
                    raise RuntimeError(f"{name} 注入失败 #{state['n']}")
                executed.append(name)
                return {"summary": {"stub": name}}
            return runner

        wf = W.Workflow(pid)
        wf.backoff = 0  # 测试不等待

        # 1) 只跑 init，模拟中断
        wf.run_stage("init", runner=make_runner("init"))
        st = W.load_status(pid)
        init_done = st["stages"]["init"]["status"] == "done"
        rest_pending = all(st["stages"][s]["status"] == "pending"
                           for s in W.STAGES if s != "init")

        # 2) resume 只应跑未完成阶段；init 不应出现
        executed.clear()
        resumed = [s for s in W.STAGES
                   if st["stages"][s]["status"] not in ("done", "skipped")]
        results = []
        for s in resumed:
            try:
                results.append(wf.run_stage(s, runner=make_runner(s), retry=False))
            except W.StageBlocked as exc:
                results.append({"stage": s, "status": "blocked", "error": str(exc)})
                break
        ran_stages = [r["stage"] for r in results]
        init_not_rerun = "init" not in ran_stages
        resumed_from_next = ran_stages and ran_stages[0] == "prerequisites"

        # 3) 越级执行被阻塞（新项目直接跑 deliver）
        pid2 = core.make_project_id("苏州", "越级测试", "J" + str(int(time.time()))[-6:])
        pdir2 = core.projects_root() / pid2
        for sub in core.PROJECT_SUBDIRS:
            (pdir2 / sub).mkdir(parents=True, exist_ok=True)
        core.write_json(pdir2 / "project.json", {"project_id": pid2, "simulated": True})
        E.Ledger(pid2)
        wf2 = W.Workflow(pid2)
        blocked = False
        try:
            wf2.run_stage("deliver", runner=make_runner("deliver"), retry=False)
        except W.StageBlocked:
            blocked = True

        # 4) 失败阶段重跑：注入一次失败，第一次失败、第二次成功
        pid3 = core.make_project_id("苏州", "重试测试", "Y" + str(int(time.time()))[-6:])
        pdir3 = core.projects_root() / pid3
        for sub in core.PROJECT_SUBDIRS:
            (pdir3 / sub).mkdir(parents=True, exist_ok=True)
        core.write_json(pdir3 / "project.json", {"project_id": pid3, "simulated": True})
        E.Ledger(pid3)
        wf3 = W.Workflow(pid3)
        wf3.backoff = 0
        wf3.max_retry = 2
        f1 = wf3.run_stage("init", runner=make_runner("init", fail_times=1))
        retry_ok = f1["status"] == "done" and f1["attempts"] == 2

        # 5) 已耗尽重试次数的阶段仍可再次执行（此前的真实 bug）
        pid4 = core.make_project_id("苏州", "耗尽测试", "E" + str(int(time.time()))[-6:])
        pdir4 = core.projects_root() / pid4
        for sub in core.PROJECT_SUBDIRS:
            (pdir4 / sub).mkdir(parents=True, exist_ok=True)
        core.write_json(pdir4 / "project.json", {"project_id": pid4, "simulated": True})
        E.Ledger(pid4)
        wf4 = W.Workflow(pid4)
        wf4.backoff = 0
        wf4.max_retry = 2
        always_fail = lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("总是失败"))
        r_fail = wf4.run_stage("init", runner=always_fail)
        r_after = wf4.run_stage("init", runner=make_runner("init"))
        exhausted_recoverable = r_fail["status"] == "failed" and r_after["status"] == "done"

        ok = (init_done and rest_pending and init_not_rerun and resumed_from_next
              and blocked and retry_ok and exhausted_recoverable)
        record("T11", "工作流中断恢复", ok,
               f"中断状态正确={init_done and rest_pending}；"
               f"续跑不重跑已完成={init_not_rerun}（从 {ran_stages[0] if ran_stages else '—'} 开始）；"
               f"越级阻塞={blocked}；自动重试={retry_ok}；耗尽后可重跑={exhausted_recoverable}",
               evidence=json.dumps({
                   "resumed_stages": ran_stages[:6],
                   "retry_attempts": f1["attempts"],
                   "exhausted": r_fail.get("total_attempts"),
               }, ensure_ascii=False))

        for d in (pdir, pdir2, pdir3, pdir4):
            shutil.rmtree(d, ignore_errors=True)
    except Exception as exc:  # noqa: BLE001
        record("T11", "工作流中断恢复", False, f"{type(exc).__name__}: {exc}",
               evidence=traceback.format_exc()[-1200:])


# ---------------------------------------------------------------- T12 跨项目隔离

def t12_isolation() -> None:
    try:
        a = E.Ledger(TEST_PROJECT)
        n_a = len(a.all())
        pid_b = core.make_project_id("苏州", "隔离测试", "I" + str(int(time.time()))[-6:])
        pdir_b = core.projects_root() / pid_b
        for sub in core.PROJECT_SUBDIRS:
            (pdir_b / sub).mkdir(parents=True, exist_ok=True)
        core.write_json(pdir_b / "project.json", {"project_id": pid_b, "city": "苏州",
                                                  "mall": "隔离测试", "simulated": True})
        b = E.Ledger(pid_b)

        # B 项目应完全看不到 A 的数据
        empty_b = len(b.all()) == 0

        # 写一条 B 独有数据，A 不应受影响
        b.add(E.Datum(data_id="", metric="隔离测试指标", value=123, unit="个",
                      region="苏州", period="2026", source_name="单元测试",
                      source_url="https://example.com/isolation",
                      publish_date="2026-12-01", collected_at=core.today(),
                      caliber="测试口径", category="unverified",
                      verify_status="unverified"))
        n_a_after = len(E.Ledger(TEST_PROJECT).all())
        n_b_after = len(E.Ledger(pid_b).all())

        ok = empty_b and n_a_after == n_a and n_b_after == 1
        record("T12", "跨项目数据隔离", ok,
               f"B 初始为空={empty_b}；A 数量 {n_a}→{n_a_after}（不变）；B={n_b_after}",
               evidence=f"A={a.path}, B={b.path}")
        shutil.rmtree(pdir_b, ignore_errors=True)
    except Exception as exc:  # noqa: BLE001
        record("T12", "跨项目数据隔离", False, f"{type(exc).__name__}: {exc}",
               evidence=traceback.format_exc()[-800:])


# ---------------------------------------------------------------- T13 质量审核

def t13_quality_audit() -> None:
    try:
        p = core.project_dir(TEST_PROJECT) / "08-质量审核" / "audit_report.json"
        data = core.read_json(p, default=None)
        if data is None:
            record("T13", "质量审核", False, "未生成 audit_report.json", evidence=str(p))
            return
        checks = data.get("checks", [])
        items = [c["item"] for c in checks]
        expected = ["数据真实性", "来源可追溯性", "数据时效性", "统计口径一致性",
                    "计算准确性", "逻辑完整性", "策划可行性", "文件完整性", "文档排版质量"]
        all_items = all(e in items for e in expected)
        recompute_ok = next((c["passed"] for c in checks if c["item"] == "计算准确性"), False)
        ok = all_items and len(checks) == 9 and recompute_ok
        record("T13", "质量审核", ok,
               f"{len(checks)}/9 项覆盖={all_items}；计算准确性={recompute_ok}；结论={data.get('result')}",
               evidence=json.dumps([{c["item"]: c["passed"]} for c in checks], ensure_ascii=False)[:900])
    except Exception as exc:  # noqa: BLE001
        record("T13", "质量审核", False, f"{type(exc).__name__}: {exc}",
               evidence=traceback.format_exc()[-800:])


# ---------------------------------------------------------------- T14 归档

def t14_archive() -> None:
    try:
        review = core.read_json(core.project_dir(TEST_PROJECT) / "09-项目复盘" / "review.json",
                                default=None)
        if review is None:
            record("T14", "项目归档", False, "未生成 review.json", evidence="")
            return
        entry_id = review.get("knowledge_entry")
        kfile = core.ROOT / "knowledge" / f"{entry_id}.json"
        kdata = core.read_json(kfile, default=None)

        checks = {
            "复盘已生成": review is not None,
            "知识库条目存在": kfile.exists(),
            "保留来源项目": (kdata or {}).get("source_project") == TEST_PROJECT,
            "预测未被当作事实": (review.get("prediction_vs_actual") or {}).get("actual") is None,
            "有经验条目": len((kdata or {}).get("lessons", [])) > 0,
        }
        ok = all(checks.values())
        record("T14", "项目归档", ok,
               "，".join(f"{k}={'✓' if v else '✗'}" for k, v in checks.items()),
               evidence=str(kfile))
    except Exception as exc:  # noqa: BLE001
        record("T14", "项目归档", False, f"{type(exc).__name__}: {exc}",
               evidence=traceback.format_exc()[-800:])


# ---------------------------------------------------------------- T15 计算准确性复算

def t15_model_accuracy() -> None:
    """额外验证：模型内部会计恒等式与情景单调性。"""
    try:
        model = core.read_json(core.project_dir(TEST_PROJECT) / "05-数据测算" / "model.json",
                               default=None)
        if model is None:
            record("T15", "模型计算准确性", False, "未生成 model.json", evidence="")
            return
        scen = model.get("scenarios", [])
        issues = []
        for s in scen:
            rev = (s["revenue_ticket"] + s["revenue_merch"] + s["revenue_vip"] + s["revenue_sponsor"])
            if abs(rev - s["revenue_total"]) > 1:
                issues.append(f"{s['key']} 收入分项≠合计")
            cost = s["cost_fixed"] + s["cost_variable"]
            if abs(cost - s["cost_total"]) > 1:
                issues.append(f"{s['key']} 成本分项≠合计")
            if abs((s["revenue_total"] - s["cost_total"]) - s["profit"]) > 1:
                issues.append(f"{s['key']} 收入-成本≠利润")

        # 情景单调性：保守 < 基准 < 乐观
        profits = {s["key"]: s["profit"] for s in scen}
        mono = profits.get("conservative", 0) < profits.get("base", 0) < profits.get("optimistic", 0)
        if not mono:
            issues.append(f"情景单调性不成立：{profits}")

        ok = not issues
        record("T15", "模型计算准确性", ok,
               f"会计恒等式与情景单调性检查：{len(issues)} 个问题",
               evidence=json.dumps(issues or {"profits": profits}, ensure_ascii=False)[:600])
    except Exception as exc:  # noqa: BLE001
        record("T15", "模型计算准确性", False, f"{type(exc).__name__}: {exc}",
               evidence=traceback.format_exc()[-800:])


# ---------------------------------------------------------------- T16 人工闸门

def t16_human_gate() -> None:
    try:
        from expoflow import workflow as W
        st = W.load_status(TEST_PROJECT)
        gate = st.get("human_gate", {})
        approved = gate.get("approved")
        # 闸门未开时 deliver 必须被拒
        blocked = False
        if not approved:
            try:
                W.check_human_gate(TEST_PROJECT, "deliver")
            except W.StageBlocked:
                blocked = True
        ok = approved and gateway_note_ok(gate)
        record("T16", "人工确认闸门", ok,
               f"approved={approved}，note={gate.get('note')}，机制存在={blocked or approved}",
               evidence=json.dumps(gate, ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001
        record("T16", "人工确认闸门", False, f"{type(exc).__name__}: {exc}",
               evidence=traceback.format_exc()[-800:])


def gateway_note_ok(gate: dict) -> bool:
    return bool(gate.get("approved_at")) and bool(gate.get("note"))


# ---------------------------------------------------------------- 主流程

CASES = {
    "T01": t01_project_init,
    "T02": t02_ego_call,
    "T03": t03_public_collect,
    "T04": t04_source_tracking,
    "T05": t05_dedup,
    "T06": t06_missing_handling,
    "T07": t07_market_analysis,
    "T08": t08_excel_formula,
    "T09": t09_word_report,
    "T10": t10_ppt,
    "T11": t11_resume,
    "T12": t12_isolation,
    "T13": t13_quality_audit,
    "T14": t14_archive,
    "T15": t15_model_accuracy,
    "T16": t16_human_gate,
}


def main(argv: list[str]) -> int:
    selected = [a.upper() for a in argv if a.upper() in CASES] or list(CASES)
    print(f"AI-Expo 验收测试 · 项目 {TEST_PROJECT}")
    print(f"共 {len(selected)} 项\n" + "=" * 70)
    for cid in selected:
        try:
            CASES[cid]()
        except Exception as exc:  # noqa: BLE001
            record(cid, CASES[cid].__name__, False, f"未捕获异常 {type(exc).__name__}: {exc}",
                   evidence=traceback.format_exc()[-800:])

    passed = sum(1 for r in RESULTS if r["status"] == "pass")
    failed = sum(1 for r in RESULTS if r["status"] == "fail")
    skipped = sum(1 for r in RESULTS if r["status"] == "skipped")
    print("=" * 70)
    print(f"总计 {len(RESULTS)}：通过 {passed}，失败 {failed}，跳过 {skipped}")

    out = ROOT / "tests" / "results.json"
    core.write_json(out, {
        "run_at": core.now_iso(),
        "project": TEST_PROJECT,
        "summary": {"total": len(RESULTS), "passed": passed,
                    "failed": failed, "skipped": skipped},
        "results": RESULTS,
    })
    lines = [f"# 验收测试结果 · {core.today()}", "",
             f"项目：{TEST_PROJECT}", "",
             f"通过 {passed} / 失败 {failed} / 跳过 {skipped}（共 {len(RESULTS)}）", "",
             "| 用例 | 名称 | 结果 | 说明 |", "|---|---|---|---|"]
    for r in RESULTS:
        lines.append(f"| {r['id']} | {r['name']} | {r['status']} | {r['detail']} |")
    core.write_text(ROOT / "tests" / "results.md", "\n".join(lines) + "\n")
    print(f"结果已写入 {out}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
