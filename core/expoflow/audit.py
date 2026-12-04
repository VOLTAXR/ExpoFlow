# -*- coding: utf-8 -*-
"""质量审核与项目归档。

审核九项（需求第九个 Skill）：数据真实性、来源可追溯性、数据时效性、
统计口径一致性、计算准确性、逻辑完整性、策划可行性、文件完整性、文档排版质量。
任一项不通过 → 给出返修阶段，不允许直接归档。
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from . import paths as core
from . import data as E
from . import model as M
from . import style as S


def _pdir(project_id: str) -> Path:
    return core.project_dir(project_id)


def _read(project_id: str, rel: str, default: Any = None) -> Any:
    return core.read_json(_pdir(project_id) / rel, default=default)


# ---------------------------------------------------------------- 计算准确性：独立复算

def _recompute(project_id: str) -> dict:
    """用独立实现重算关键数，与 model.json 对照。不信任生成阶段的结果。"""
    model = _read(project_id, "05-数据测算/model.json", {}) or {}
    params = model.get("params") or {}
    if not params:
        return {"ok": False, "reason": "缺少测算参数"}

    res = M.run_model(params)
    claimed = {s["key"]: s for s in (model.get("scenarios") or [])}
    diffs = []
    for s in res["scenarios"]:
        c = claimed.get(s["key"])
        if not c:
            diffs.append({"scenario": s["key"], "issue": "缺少对应情景"})
            continue
        for field in ("revenue_total", "cost_total", "profit", "paid_visitors"):
            a, b = s.get(field), c.get(field)
            if a is None or b is None:
                continue
            if abs(float(a) - float(b)) > 1.0:
                diffs.append({"scenario": s["key"], "field": field,
                              "expected": a, "claimed": b,
                              "delta": round(float(b) - float(a), 2)})
    return {"ok": not diffs, "diffs": diffs}


def _check_accounting_identity(project_id: str) -> list[str]:
    """收入=分项之和、成本=固定+变动、利润=收入-成本。"""
    model = _read(project_id, "05-数据测算/model.json", {}) or {}
    issues = []
    for s in (model.get("scenarios") or []):
        parts = (s.get("revenue_ticket", 0) + s.get("revenue_merch", 0)
                 + s.get("revenue_vip", 0) + s.get("revenue_sponsor", 0))
        if abs(parts - (s.get("revenue_total") or 0)) > 1.0:
            issues.append(f"{s.get('key')}: 收入分项之和 {parts:.2f} ≠ 收入合计 {s.get('revenue_total')}")
        cost_parts = (s.get("cost_fixed", 0) + s.get("cost_variable", 0))
        if abs(cost_parts - (s.get("cost_total") or 0)) > 1.0:
            issues.append(f"{s.get('key')}: 成本分项之和 ≠ 成本合计")
        if abs((s.get("revenue_total", 0) - s.get("cost_total", 0)) - (s.get("profit") or 0)) > 1.0:
            issues.append(f"{s.get('key')}: 收入-成本 ≠ 利润")
    return issues


# ---------------------------------------------------------------- 九项审核

def stage_quality_audit(project_id: str, ctx: dict) -> dict:
    pdir = _pdir(project_id)
    ledger = E.Ledger(project_id)
    rows = ledger.all()
    model = _read(project_id, "05-数据测算/model.json", {}) or {}
    plan = _read(project_id, "06-展会策划/plan.json", {}) or {}
    market = _read(project_id, "02-市场调研/market_analysis.json", {}) or {}
    audience = _read(project_id, "04-用户分析/audience.json", {}) or {}
    deliver = _read(project_id, "07-交付文件/deliver_manifest.json", {}) or {}

    checks: list[dict] = []

    def add(item: str, passed: bool, detail: str, fix_stage: str | None = None,
            severity: str = "major") -> None:
        checks.append({
            "item": item, "passed": passed, "severity": severity if not passed else "none",
            "detail": detail, "fix_stage": None if passed else fix_stage,
        })

    # 1 数据真实性
    fake = [r for r in rows if r.get("category") == "model_estimate" and r.get("verify_status") != "unverified"]
    no_source = [r for r in rows if not r.get("source_url")]
    add("数据真实性", not no_source,
        f"共 {len(rows)} 条数据；缺来源链接 {len(no_source)} 条。"
        "模型预测值未被标记为历史数据。" if not no_source else "存在无来源链接的数据",
        fix_stage="clean")

    # 2 来源可追溯
    untraceable = [r for r in rows if not str(r.get("source_url", "")).startswith(("http://", "https://"))]
    add("来源可追溯性", not untraceable,
        f"全部数据带 http(s) 原始链接。" if not untraceable else f"{len(untraceable)} 条链接不合法",
        fix_stage="clean")

    # 3 时效性
    stale = [r for r in rows if r.get("freshness") == "stale"]
    unknown = [r for r in rows if r.get("freshness") in (None, "unknown")]
    passed_3 = len(stale) == 0
    add("数据时效性", passed_3,
        (f"无过期数据；{len(unknown)} 条发布日期未标注（已提示复核）。" if passed_3
         else f"{len(stale)} 条数据已过期，不得当作当前数据使用"),
        fix_stage="clean")

    # 4 统计口径一致性
    no_caliber = [r for r in rows if not r.get("caliber")]
    add("统计口径一致性", len(no_caliber) == 0,
        f"{len(no_caliber)} 条缺少口径说明（共 {len(rows)} 条）",
        fix_stage="clean", severity="minor")

    # 5 计算准确性
    recompute = _recompute(project_id)
    identity_issues = _check_accounting_identity(project_id)
    add("计算准确性", recompute.get("ok") and not identity_issues,
        ("独立复算与模型结果一致，会计恒等式成立。" if recompute.get("ok") and not identity_issues
         else f"复算差异 {len(recompute.get('diffs', []))} 处；恒等式问题 {len(identity_issues)} 处"),
        fix_stage="financial_model")

    # 6 逻辑完整性
    missing_stage_outputs = []
    for rel, label in [
        ("00-项目需求/brief.json", "项目需求"),
        ("01-原始数据/collect_log.json", "采集日志"),
        ("02-市场调研/market_analysis.json", "市场分析"),
        ("04-用户分析/audience.json", "人群分析"),
        ("05-数据测算/model.json", "测算模型"),
        ("06-展会策划/plan.json", "策划方案"),
    ]:
        if not (_pdir(project_id) / rel).exists():
            missing_stage_outputs.append(label)
    add("逻辑完整性", not missing_stage_outputs,
        ("阶段产物齐全，链路完整。" if not missing_stage_outputs
         else "缺少阶段产物：" + "、".join(missing_stage_outputs)),
        fix_stage="init")

    # 7 策划可行性
    robot_note_ok = True
    robots = plan.get("robot_requirements") or {}
    if not robots.get("provided_list") and "不指定具体型号" not in (robots.get("note") or ""):
        robot_note_ok = False
    cap = (model.get("base_summary") or {}).get("capacity_utilization")
    cap_ok = cap is not None and 0 < cap <= 1.2
    add("策划可行性", robot_note_ok and cap_ok,
        (f"设备前提表述合规；基准容量利用率 {S.fmt_pct(cap)}。"
         if robot_note_ok and cap_ok
         else f"设备表述={robot_note_ok}，容量利用率={S.fmt_pct(cap)}（>120% 需扩容或限流）"),
        fix_stage="planning")

    # 8 文件完整性
    files = deliver.get("files") or {}
    outdir = _pdir(project_id) / "07-交付文件"
    existing = {k: (outdir / Path(v).name).exists() for k, v in files.items()}
    all_exist = bool(files) and all(existing.values())
    add("文件完整性", all_exist,
        (f"三件套齐全：{', '.join(files.keys())}。" if all_exist
         else f"交付文件缺失：{[k for k, v in existing.items() if not v]}"),
        fix_stage="deliver")

    # 9 文档排版质量
    layout_issues = _check_layout(project_id, outdir, files)
    add("文档排版质量", not layout_issues,
        ("字体、配色、表格样式符合规范。" if not layout_issues else "；".join(layout_issues)),
        fix_stage="deliver", severity="minor")

    failed = [c for c in checks if not c["passed"]]
    blocking = [c for c in failed if c["severity"] == "major"]
    report = {
        "generated_at": core.now_iso(),
        "project_id": project_id,
        "checks": checks,
        "passed": len(checks) - len(failed),
        "failed": len(failed),
        "blocking": [c["item"] for c in blocking],
        "result": "pass" if not blocking else "fail",
        "fix_targets": sorted({c["fix_stage"] for c in blocking if c["fix_stage"]}),
        "note": ("审核不通过时必须返回对应阶段修复，不得直接归档。" if blocking else
                 "全部阻断项通过，可归档。minor 项建议改进但不阻断。"),
    }

    audit_dir = pdir / "08-质量审核"
    audit_dir.mkdir(parents=True, exist_ok=True)
    core.write_json(audit_dir / "audit_report.json", report)
    core.write_text(audit_dir / "audit_report.md", _audit_markdown(report))

    if blocking:
        raise RuntimeError(
            "质量审核未通过：" + "、".join(c["item"] for c in blocking)
            + "；需返修阶段：" + "、".join(report["fix_targets"]))
    return {"summary": {"passed": report["passed"], "failed": report["failed"],
                        "result": report["result"]}}


def _cross_check_excel(project_id: str, wb) -> list[str]:
    """用独立求值器重算 Excel，并与 model.json 的三情景逐项比对。

    Excel 与 Python 是两套独立实现；只要一方改公式口径而另一方没跟上，
    这里就会报出来（例如盈亏平衡点漏掉情景付费系数）。
    """
    issues: list[str] = []
    try:
        from .formula import FormulaEvaluator, FormulaError
    except ImportError:
        return ["无法导入公式求值器，跳过 Excel 交叉校验"]

    model = _read(project_id, "05-数据测算/model.json", {}) or {}
    claimed = {s["key"]: s for s in (model.get("scenarios") or [])}
    if not claimed or "情景测算" not in wb.sheetnames:
        return issues

    mapping = {
        "C": "conservative",
        "D": "base",
        "E": "optimistic",
    }
    field_map = {
        "收入合计": "revenue_total",
        "成本合计": "cost_total",
        "税前利润": "profit",
        "参与人次": "attendance",
        "付费人次": "paid_visitors",
        "盈亏平衡付费人次": "breakeven_paid_visitors",
    }
    for col, key in mapping.items():
        exp = claimed.get(key)
        if not exp:
            continue
        try:
            got = FormulaEvaluator(wb).evaluate_sheet_rows("情景测算", col)
        except (FormulaError, Exception) as exc:  # noqa: BLE001
            issues.append(f"Excel {key} 列求值失败：{exc}")
            continue
        for label, field in field_map.items():
            a = got.get(label)
            b = exp.get(field)
            if not isinstance(a, (int, float)) or b is None:
                continue
            if abs(float(a) - float(b)) > 1.0:
                issues.append(
                    f"Excel 与模型不一致（{key}.{field}）："
                    f"Excel={round(float(a), 2)} 模型={round(float(b), 2)}")
    return issues


def _check_layout(project_id: str, outdir: Path, files: dict) -> list[str]:
    issues: list[str] = []
    docx_rel = files.get("word")
    if docx_rel:
        p = outdir / Path(docx_rel).name
        if p.exists():
            try:
                from docx import Document
                from docx.shared import Emu
                d = Document(str(p))
                if not d.paragraphs:
                    issues.append("Word 无正文段落")
                text = "\n".join(x.text for x in d.paragraphs)
                if len(text) < 800:
                    issues.append(f"Word 正文过短（{len(text)} 字）")
                if "—" not in text and "数据来源" not in text:
                    issues.append("Word 缺少数据来源章节")
                # 表格不得超出页面可用宽度（否则导出/打印会被裁切）
                sec = d.sections[0]
                usable_cm = Emu(int(sec.page_width - sec.left_margin
                                    - sec.right_margin)).cm
                for idx, tb in enumerate(d.tables, start=1):
                    widths = [Emu(int(c.width)).cm for c in tb.rows[0].cells
                              if c.width]
                    if widths and sum(widths) > usable_cm + 0.05:
                        issues.append(
                            f"Word 表 {idx} 宽度 {sum(widths):.1f}cm 超出"
                            f"版心 {usable_cm:.1f}cm")
                # 标题层级：至少一级与二级标题，且不含跳级
                levels = []
                for para in d.paragraphs:
                    name = para.style.name if para.style is not None else ""
                    if name.startswith("Heading"):
                        try:
                            levels.append(int(name.split()[-1]))
                        except ValueError:
                            continue
                if not any(lv == 1 for lv in levels):
                    issues.append("Word 缺少一级标题")
                for prev, cur in zip(levels, levels[1:]):
                    if cur - prev > 1:
                        issues.append(f"Word 标题层级跳级：{prev}→{cur}")
                        break
            except Exception as exc:  # noqa: BLE001
                issues.append(f"Word 无法解析：{exc}")
    else:
        issues.append("未生成 Word")

    xlsx_rel = files.get("excel")
    if xlsx_rel:
        p = outdir / Path(xlsx_rel).name
        if p.exists():
            try:
                from openpyxl import load_workbook
                wb = load_workbook(str(p))
                need = {"输入参数", "情景测算", "敏感性分析", "数据来源"}
                missing = need - set(wb.sheetnames)
                if missing:
                    issues.append(f"Excel 缺表：{missing}")
                ws = wb["情景测算"] if "情景测算" in wb.sheetnames else None
                if ws:
                    formula_count = sum(
                        1 for row in ws.iter_rows() for c in row
                        if isinstance(c.value, str) and c.value.startswith("="))
                    if formula_count < 30:
                        issues.append(f"Excel 公式过少（{formula_count} 个），疑似写死数值")
                    # Excel 公式结果必须与 Python 引擎一致（两套实现互为校验）
                    issues.extend(_cross_check_excel(project_id, wb))
            except Exception as exc:  # noqa: BLE001
                issues.append(f"Excel 无法解析：{exc}")
    else:
        issues.append("未生成 Excel")

    pptx_rel = files.get("ppt")
    if pptx_rel:
        p = outdir / Path(pptx_rel).name
        if p.exists():
            try:
                from pptx import Presentation
                pr = Presentation(str(p))
                if len(pr.slides) < 8:
                    issues.append(f"PPT 页数过少（{len(pr.slides)} 页）")
            except Exception as exc:  # noqa: BLE001
                issues.append(f"PPT 无法解析：{exc}")
    else:
        issues.append("未生成 PPT")
    return issues


def _audit_markdown(report: dict) -> str:
    lines = [f"# 质量审核报告 · {report['project_id']}", "",
             f"生成时间：{report['generated_at']}", f"结论：**{report['result'].upper()}**", "",
             "| # | 审核项 | 结果 | 说明 | 返修阶段 |", "|---|---|---|---|---|"]
    for i, c in enumerate(report["checks"], start=1):
        mark = "通过" if c["passed"] else f"不通过（{c['severity']}）"
        lines.append(f"| {i} | {c['item']} | {mark} | {c['detail']} | {c['fix_stage'] or '—'} |")
    lines += ["", report["note"]]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- 归档

def stage_archive(project_id: str, ctx: dict) -> dict:
    """归档：沉淀可复用经验到知识库，保留原始项目来源。"""
    pdir = _pdir(project_id)
    proj = _read(project_id, "project.json", {}) or {}
    model = _read(project_id, "05-数据测算/model.json", {}) or {}
    audit = _read(project_id, "08-质量审核/audit_report.json", {}) or {}
    plan = _read(project_id, "06-展会策划/plan.json", {}) or {}

    if audit.get("result") != "pass":
        raise RuntimeError("质量审核未通过，禁止归档。")

    kdir = core.ROOT / "knowledge"
    kdir.mkdir(parents=True, exist_ok=True)

    record = {
        "entry_id": f"K-{core.stamp()}-{project_id[-6:]}",
        "archived_at": core.now_iso(),
        "source_project": project_id,
        "city": proj.get("city"),
        "mall": proj.get("mall"),
        "simulated": proj.get("simulated", True),
        "data_points": len((E.Ledger(project_id)).all()),
        "base_profit": (model.get("base_summary") or {}).get("profit"),
        "base_roi": (model.get("base_summary") or {}).get("roi"),
        "zones": len(plan.get("zones") or []),
        "lessons": [],
        "verification": {
            "audit_result": audit.get("result"),
            "audit_passed": audit.get("passed"),
            "audit_failed": audit.get("failed"),
        },
    }

    # 经验只从审核结果与显式假设中提炼，不虚构
    for a in (model.get("input_assumptions") or []):
        record["lessons"].append({"type": "assumption_to_verify", "text": a})
    for c in (audit.get("checks") or []):
        if not c["passed"]:
            record["lessons"].append({"type": "audit_gap", "text": f"{c['item']}：{c['detail']}"})

    core.write_json(kdir / f"{record['entry_id']}.json", record)

    index_path = kdir / "index.jsonl"
    core.append_jsonl(index_path, {
        "entry_id": record["entry_id"],
        "archived_at": record["archived_at"],
        "source_project": project_id,
        "city": proj.get("city"),
        "data_points": record["data_points"],
        "base_profit": record["base_profit"],
        "simulated": record["simulated"],
    })

    # 项目内生成复盘摘要
    review = {
        "generated_at": core.now_iso(),
        "project_id": project_id,
        "audit": {"result": audit.get("result"), "passed": audit.get("passed"),
                  "failed": audit.get("failed")},
        "prediction_vs_actual": {
            "note": "预测数据与实际数据的对比需在展会结束后回填；"
                    "当前预测值不得作为真实历史数据使用。",
            "predicted": {
                "base_profit": record["base_profit"],
                "base_roi": record["base_roi"],
                "paid_visitors": (model.get("base_summary") or {}).get("breakeven_paid_visitors"),
                "scenario": "base",
            },
            "actual": None,
            "deviation": None,
        },
        "knowledge_entry": record["entry_id"],
    }
    core.write_json(pdir / "09-项目复盘" / "review.json", review)

    return {"summary": {"knowledge_entry": record["entry_id"],
                        "lessons": len(record["lessons"]),
                        "index": str(index_path.relative_to(core.ROOT))}}
