# -*- coding: utf-8 -*-
"""交付物生成阶段 + 质量审核 + 归档。

deliver 产出三件套：Word 调研/分析报告、Excel 测算模型、PPT 策划案。
quality_audit 按九项标准打分并给出返修阶段指引。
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


# ---------------------------------------------------------------- deliver

def stage_deliver(project_id: str, ctx: dict) -> dict:
    """生成三件套。缺少可选渲染库时降级而非报错（核心承诺：最小依赖可跑）。"""
    # 延迟导入：缺 python-docx / openpyxl / python-pptx 时，
    # 不能因为 import 就认为"阶段未实现"，更不能整体失败。
    try:
        from .render import docx as DOCX
    except ImportError:
        DOCX = None
    try:
        from .render import xlsx as XLSX
    except ImportError:
        XLSX = None
    try:
        from .render import pptx as PPTX
    except ImportError:
        PPTX = None

    pdir = _pdir(project_id)
    outdir = pdir / "07-交付文件"
    outdir.mkdir(parents=True, exist_ok=True)

    proj = _read(project_id, "project.json", {}) or {}
    ledger = E.Ledger(project_id)
    rows = ledger.all()
    model = _read(project_id, "05-数据测算/model.json", {}) or {}
    plan = _read(project_id, "06-展会策划/plan.json", {}) or {}
    market = _read(project_id, "02-市场调研/market_analysis.json", {}) or {}
    audience = _read(project_id, "04-用户分析/audience.json", {}) or {}

    simulated = bool(proj.get("simulated", True))
    city = proj.get("city") or "未命名城市"
    mall = proj.get("mall") or "未命名商场"
    produced: dict[str, str] = {}
    skipped: list[dict] = []

    # ---------------- Word：市场调研与分析报告
    if DOCX is None:
        skipped.append({"format": "word", "reason": "未安装 python-docx"})
    else:
        doc_path = outdir / f"{city}{mall}机器人展会市场调研与分析报告.docx"
        _build_word(doc_path, city, mall, simulated, rows, market, audience,
                    model, plan, DOCX)
        produced["word"] = str(doc_path.relative_to(pdir))

    # ---------------- Excel：商业测算模型
    if XLSX is None:
        skipped.append({"format": "excel", "reason": "未安装 openpyxl"})
    else:
        xlsx_path = outdir / f"{city}{mall}机器人展会商业测算模型.xlsx"
        params = (model.get("params") or dict(M.DEFAULT_PARAMS))
        xm = XLSX.ExcelModel(f"{city}{mall}机器人展会商业测算模型", params,
                             simulated=simulated)
        xm.fill_sensitivity(model.get("sensitivity", []))
        xm.add_data_sheet(rows)
        xm.add_notes_sheet([
            "1. 黄色单元格为可编辑输入参数；修改后「情景测算」自动重算。",
            "2. 三情景差异来自情景系数（参与系数、付费系数），其余参数保持一致。",
            "3. 「敏感性分析」为 Python 引擎在基准参数下的计算结果，属模型预测，不是历史事实。",
            "4. 商场内部经营数据不得编造；客流参数须由商场实测或书面提供。",
            "5. 所有外部数据可在「数据来源」表点击原始链接追溯。",
        ])
        xm.save(xlsx_path)
        produced["excel"] = str(xlsx_path.relative_to(pdir))

    # ---------------- PPT：策划方案
    if PPTX is None:
        skipped.append({"format": "ppt", "reason": "未安装 python-pptx"})
    else:
        ppt_path = outdir / f"{city}{mall}机器人展会策划方案.pptx"
        _build_ppt(ppt_path, city, mall, simulated, plan, model, market, PPTX)
        produced["ppt"] = str(ppt_path.relative_to(pdir))

    if not produced:
        raise RuntimeError(
            "没有任何可用的渲染库，无法生成交付文件。"
            "请安装 python-docx / openpyxl / python-pptx 后重试："
            "pip install python-docx openpyxl python-pptx"
        )

    # ---------------- 交付清单
    manifest = {
        "generated_at": core.now_iso(),
        "project_id": project_id,
        "simulated": simulated,
        "files": produced,
        "skipped": skipped,
        "data_points_used": len(rows),
        "human_confirmed": bool((_read(project_id, "06-展会策划/human_gate.json", {}) or {}).get("approved")),
        "note": ("模拟测试数据，不得对外交付。" if simulated else
                 "正式项目文件，对外交付需再次人工审核。"),
    }
    core.write_json(outdir / "deliver_manifest.json", manifest)
    if skipped:
        core.log_event(project_id, "deliver", "warn",
                       "部分格式因缺少可选依赖被跳过", skipped=skipped)
    return {"summary": {"files": len(produced), **produced, "skipped": skipped}}


def _build_word(path: Path, city: str, mall: str, simulated: bool,
                rows: list[dict], market: dict, audience: dict,
                model: dict, plan: dict, DOCX) -> None:
    wr = DOCX.WordReport(
        title=f"{city}机器人展会市场调研与分析报告",
        subtitle=f"{mall} · 商场机器人互动体验展可行性研究",
        simulated=simulated,
    )

    # 目录
    wr.h1("目录")
    wr.toc_placeholder()
    wr.page_break()

    # 执行摘要
    wr.h1("一、执行摘要")
    base = (model.get("base_summary") or {})
    conclusions = market.get("conclusions") or []
    wr.para("本报告基于公开渠道采集的城市统计与商业数据，对"
            f"{city}{mall}落地机器人互动体验展的市场基础与商业可行性做初步判断。")
    if conclusions:
        for c in conclusions:
            wr.bullet(c)
    if base:
        wr.callout(
            "核心测算结论（基准情景）",
            f"预计参与人次 {S.fmt_num(base.get('attendance'), 0)} 人，"
            f"其中付费 {S.fmt_num(base.get('paid_visitors'), 0)} 人；"
            f"收入 {S.fmt_money(base.get('revenue_total'))} 元，成本 {S.fmt_money(base.get('cost_total'))} 元，"
            f"税前利润 {S.fmt_money(base.get('profit'))} 元，"
            f"投资回报率 {S.fmt_pct(base.get('roi'))}。"
            f"盈亏平衡所需付费人次约 {S.fmt_num(base.get('breakeven_paid_visitors'), 0)} 人。",
            kind="risk" if (base.get("profit") or 0) < 0 else "info",
        )
    wr.para("需注意：测算结果属模型预测，不是已发生事实。商场内部经营数据、"
            "实际设备清单与实际预算为人工确认项，确认前结论应视为待验证。",
            color=S.GREY, size=9.5)

    # 数据来源说明
    wr.h1("二、数据来源与统计口径")
    stats = (model.get("data_stats") or {})
    wr.para(f"本次共登记外部数据 {len(rows)} 条，其中缺失值 {sum(1 for r in rows if r.get('value') is None)} 条。"
            "缺失数据一律保留为空，不做自动填充。")
    if rows:
        headers = ["编号", "指标", "数值", "单位", "统计周期", "来源", "分类"]
        table_rows = []
        for r in rows[:30]:
            v = r.get("value")
            src = r.get("source_name") or ""
            # 来源名过长会把单元格撑成很高的行，影响可读性
            if len(src) > 12:
                src = src[:11] + "…"
            table_rows.append([
                r.get("data_id"), r.get("metric"),
                S.fmt_num(v, 2) if isinstance(v, (int, float)) else (v or "—"),
                r.get("unit") or "—",
                r.get("period") or "未标注",
                src,
                S.CATEGORY_LABEL.get(r.get("category"), r.get("category")),
            ])
        wr.table(headers, table_rows, caption="表 2-1 本次采集数据汇总（前 30 条）",
                 widths=[1.6, 3.0, 2.0, 1.4, 2.0, 3.2, 2.2],
                 align_right_cols=[2])

    # 市场分析
    wr.h1("三、城市市场基础分析")
    for f in (market.get("findings") or []):
        if f.get("status") == "ok":
            wr.h2(f.get("metric"))
            wr.para(f"数值：{S.fmt_num(f.get('value'), 2)} {f.get('unit') or ''}；"
                    f"统计周期：{f.get('period') or '未标注'}；来源：{f.get('source')}。")
        else:
            wr.h2(f.get("metric"))
            wr.para("未采集到该指标数据。本报告不对该指标做推断或估算。", color=S.RED)

    # 人群分析
    wr.h1("四、目标人群分析")
    wr.para("下表区分了「有数据支撑」与「结构推理」两类判断。"
            "inferred（推理）项不得在对外材料中表述为调查结论。")
    seg_rows = []
    for s in (audience.get("segments") or []):
        seg_rows.append([
            s.get("segment"), s.get("priority"),
            "数据支撑" if s.get("evidence_type") == "surveyed" else "结构推理",
            s.get("willingness_to_pay") or "—",
            "、".join((s.get("needs") or [])[:3]),
        ])
    if seg_rows:
        wr.table(["人群", "优先级", "证据类型", "付费意愿", "核心需求"],
                 seg_rows, caption="表 4-1 人群画像与证据强度",
                 widths=[2.8, 1.6, 2.0, 2.6, 6.0])

    # 商业测算
    wr.h1("五、商业测算")
    scenarios = model.get("scenarios") or []
    if scenarios:
        srows = []
        for s in scenarios:
            srows.append([
                s.get("label"),
                S.fmt_num(s.get("attendance"), 0),
                S.fmt_money(s.get("revenue_total")),
                S.fmt_money(s.get("cost_total")),
                S.fmt_money(s.get("profit")),
                S.fmt_pct(s.get("roi")),
                S.fmt_pct(s.get("capacity_utilization")),
            ])
        wr.table(["情景", "参与人次", "收入(元)", "成本(元)", "税前利润(元)", "ROI", "容量利用率"],
                 srows, caption="表 5-1 三情景测算结果",
                 widths=[1.8, 2.4, 2.6, 2.6, 2.8, 1.8, 2.4],
                 align_right_cols=[1, 2, 3, 4, 5, 6])

    if model.get("sensitivity"):
        wr.h2("敏感性分析")
        wr.para("按单因子 ±10%/±20% 变动测算税前利润波动，波动越大说明该假设越需要复核。")
        srows = []
        for s in model["sensitivity"]:
            srows.append([
                s.get("label"),
                S.fmt_num(s.get("base_value"), 2),
                S.fmt_money(s.get("-20%")),
                S.fmt_money(s.get("+0%")),
                S.fmt_money(s.get("+20%")),
                S.fmt_money(s.get("swing")),
            ])
        wr.table(["驱动因子", "基准值", "-20%", "基准", "+20%", "波动幅度"],
                 srows, caption="表 5-2 单因子敏感性（税前利润，元）",
                 widths=[3.0, 2.4, 2.6, 2.6, 2.6, 2.6],
                 align_right_cols=[1, 2, 3, 4, 5])

    if model.get("input_assumptions"):
        wr.callout("测算假设提示", "；".join(model["input_assumptions"]), kind="risk")

    # 策划概要
    wr.h1("六、展会策划概要")
    pos = plan.get("positioning") or {}
    if pos:
        wr.para(pos.get("one_line") or "")
        wr.para(f"目标客群：{pos.get('target') or '—'}")
        wr.para(f"差异化：{pos.get('differentiation') or '—'}")
    if plan.get("highlights"):
        wr.h2("核心亮点")
        for h in plan["highlights"]:
            wr.bullet(h)
    if plan.get("zones"):
        wr.h2("展区规划")
        zrows = [[z.get("name"), z.get("area_sqm"), z.get("function"), z.get("capacity_per_hour")]
                 for z in plan["zones"]]
        wr.table(["展区", "面积(㎡)", "功能", "每小时承载"],
                 zrows, caption="表 6-1 展区功能与承载",
                 widths=[3.0, 2.2, 7.0, 2.6], align_right_cols=[1, 3])
    rr = plan.get("robot_requirements") or {}
    if rr.get("note"):
        wr.callout("设备前提", rr["note"], kind="risk")

    if plan.get("risks"):
        wr.h2("风险与预案")
        for r in plan["risks"]:
            wr.bullet(f"{r.get('risk')} → {r.get('mitigation')}")

    # 附录
    wr.page_break()
    DOCX.append_sources(wr, rows)

    wr.h1("附录：方法说明与限制")
    wr.bullet("数据采集通过浏览器自动化访问公开页面完成，遵守站点访问控制，不绕过验证码。")
    wr.bullet("数值抽取基于页面原文正则匹配，原文片段保存在台账 excerpt 字段以便复核。")
    wr.bullet("测算模型全部由 Python 计算，参数与公式在 Excel 中可见可改。")
    wr.bullet("商场内部经营数据、设备清单、实际预算未获取时使用显式假设，并在正文标注。")
    wr.bullet("本报告不构成商业承诺，对外发布前需人工审核。")

    wr.save(path)


def _build_ppt(path: Path, city: str, mall: str, simulated: bool,
               plan: dict, model: dict, market: dict, PPTX) -> None:
    # 封面已由 cover() 打印「机器人展会策划方案」小标题，
    # 主标题只写「城市 · 商场」，避免同一句重复出现两次。
    deck = PPTX.Deck(f"{city} · {mall}", "机器人互动体验展", simulated=simulated)
    base = model.get("base_summary") or {}
    deck.cover([
        f"提案方：AI-Expo 展会策划系统",
        f"城市：{city}｜场地：{mall}",
        f"日期：{core.today()}",
    ])

    deck.section("01", "项目定位")
    pos = plan.get("positioning") or {}
    theme = plan.get("theme") or {}
    deck.bullets("一句话定位",
                 [pos.get("one_line") or "待确认",
                  f"主题：{theme.get('name') or '待确认'}",
                  f"目标客群：{pos.get('target') or '待确认'}"],
                 kicker="定位 · POSITIONING",
                 note="定位与主题为策划建议，需人工确认后方可对外。")

    deck.kpi_row("核心测算指标（基准情景）", [
        (S.fmt_num(base.get("paid_visitors"), 0), "付费人次", "基准情景参与人次转化结果"),
        (S.fmt_money(base.get("revenue_total")), "收入（元）", "门票＋周边＋增值＋赞助"),
        (S.fmt_money(base.get("profit")), "税前利润（元）", "收入减成本，负数表示需调价或降本"),
        (S.fmt_pct(base.get("roi")), "投资回报率", "税前利润÷成本合计"),
    ], kicker="测算 · FINANCIALS",
        note="模型预测值，非历史事实。参数可在配套 Excel 中修改重算。")

    deck.section("02", "内容策划")
    if plan.get("highlights"):
        deck.bullets("四大亮点", plan["highlights"], kicker="亮点 · HIGHLIGHTS")
    if plan.get("zones"):
        zrows = [[z.get("name"), f"{z.get('area_sqm')}㎡", z.get("capacity_per_hour")]
                 for z in plan["zones"]]
        deck.table("展区规划与承载", ["展区", "面积", "每小时承载"], zrows,
                   kicker="空间 · ZONES", col_widths=[4.5, 3.0, 3.5])

    if plan.get("journey"):
        deck.bullets("观众动线", plan["journey"], kicker="体验 · JOURNEY")

    deck.section("03", "商业验证")
    scen = model.get("scenarios") or []
    if scen:
        deck.chart_bar("三情景税前利润对比",
                       [s.get("label") for s in scen],
                       {"税前利润（元）": [s.get("profit") for s in scen]},
                       kicker="情景 · SCENARIOS",
                       note="保守/乐观差异来自参与系数与付费系数。",
                       number_format="#,##0")
    if model.get("sensitivity"):
        sens = [s.get("label") for s in model["sensitivity"]]
        swing = [s.get("swing") for s in model["sensitivity"]]
        deck.chart_bar("敏感性：利润波动幅度", sens, {"波动（元）": swing},
                       kicker="敏感性 · SENSITIVITY", horizontal=True,
                       note="波动越大，该假设越需要现场验证。")

    deck.section("04", "风险与下一步")
    if plan.get("risks"):
        deck.risk("关键风险与应对",
                  [(r.get("risk"), r.get("mitigation")) for r in plan["risks"][:4]])
    deck.closing("下一步：确认三件事", "① 实际预算　② 设备清单　③ 最终策划方向")

    deck.save(path)
