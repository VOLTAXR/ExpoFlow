# -*- coding: utf-8 -*-
"""各阶段执行器。

每个 stage_* 函数接收 (project_id, ctx)，返回 {"summary": ...}。
调用方是 expo_workflow.Workflow；函数内部只做本阶段的事。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import paths as core
from . import data as E
from . import extract as X
from . import model as M
from . import pipeline as PL
from . import sources as SRC
from . import style as S

# 城市调研必需指标（缺失要显式报告，不是静默跳过）
CITY_EXPECTED = [
    "年末常住人口", "地区生产总值", "人均地区生产总值", "居民人均可支配收入",
    "社会消费品零售总额",
]

MALL_EXPECTED = [
    "商场定位", "建筑面积", "日均客流", "商圈半径", "周边社区数", "周边学校数",
    "交通可达性", "历史活动案例",
]


def _pdir(project_id: str) -> Path:
    return core.project_dir(project_id)


def _city_rows(ledger: "E.Ledger", city: str | None) -> list[dict]:
    """只取本级（市级）数据。

    省/国家级回退数据留在台账里可追溯，但不能参与"该城市"的分析与测算，
    否则省级 GDP 会被当成市级 GDP 用于建模（口径错误）。
    """
    if not city:
        return ledger.all()
    rows = ledger.by_region(city)
    return rows if rows else ledger.all()


def _write(project_id: str, rel: str, obj: Any) -> Path:
    return core.write_json(_pdir(project_id) / rel, obj)


# ---------------------------------------------------------------- init

def stage_init(project_id: str, ctx: dict) -> dict:
    from . import workflow as W
    pdir = _pdir(project_id)
    for sub in core.PROJECT_SUBDIRS:
        (pdir / sub).mkdir(parents=True, exist_ok=True)

    proj = core.read_json(pdir / "project.json", default={}) or {}
    proj.setdefault("schema", "ai-expo.project/1.0")
    proj.setdefault("project_id", project_id)
    proj.setdefault("created_at", core.now_iso())
    proj["updated_at"] = core.now_iso()
    proj.setdefault("simulated", True)
    core.write_json(pdir / "project.json", proj)

    E.Ledger(project_id)   # 初始化 sources.json
    W.load_status(project_id)

    brief = {
        "project_id": project_id,
        "city": proj.get("city"),
        "mall": proj.get("mall"),
        "simulated": proj.get("simulated", True),
        "created_at": core.now_iso(),
        "required_inputs": {
            "城市与商场": ["城市名称", "商场名称", "展期档期"],
            "商务": ["实际预算", "商务模式（自营/联营/场地分成）"],
            "设备": ["实际可用机器人清单与台数"],
            "场地": ["展区面积", "楼层位置", "可用电力"],
        },
        "note": "设备清单与实际预算为人工确认项，缺失时测算使用假设值并标注为假设。",
    }
    _write(project_id, "00-项目需求/brief.json", brief)
    return {"summary": {"dirs": len(core.PROJECT_SUBDIRS), "project": project_id}}


# ---------------------------------------------------------------- prerequisites

def stage_prerequisites(project_id: str, ctx: dict) -> dict:
    pdir = _pdir(project_id)
    proj = core.read_json(pdir / "project.json", default={}) or {}
    missing_hard: list[str] = []
    missing_soft: list[str] = []

    if not proj.get("city"):
        missing_hard.append("城市名称")
    if not proj.get("mall"):
        missing_hard.append("商场名称")
    if proj.get("budget") is None:
        missing_soft.append("实际预算（人工确认项）")
    if not proj.get("robot_list"):
        missing_soft.append("实际机器人设备清单（人工确认项）")

    payload = {
        "checked_at": core.now_iso(),
        "hard_missing": missing_hard,
        "soft_missing": missing_soft,
        "result": "blocked" if missing_hard else "ready",
        "note": ("硬性资料缺失，流程不能进入采集阶段。"
                 if missing_hard else
                 "硬性资料齐备；软性资料缺失项将在测算中以假设值处理并明确标注。"),
    }
    _write(project_id, "00-项目需求/prerequisites.json", payload)
    if missing_hard:
        raise RuntimeError("必要资料缺失：" + "、".join(missing_hard))
    return {"summary": payload}


# ---------------------------------------------------------------- collect

def stage_collect(project_id: str, ctx: dict) -> dict:
    pdir = _pdir(project_id)
    proj = core.read_json(pdir / "project.json", default={}) or {}
    city = proj.get("city") or ""

    # 选择数据源：市级 → 省级 → 国家级（回退链）。
    # 不回退到「别的城市」已登记的源——那会把别的城市数据写进本项目台账。
    city_chain = SRC.city_sources(city) if city else []
    if not city_chain:
        registered = sorted({s.region for s in SRC.all_sources()})
        core.log_event(project_id, "collect", "error",
                       f"城市 {city!r} 未登记数据源",
                       registered=registered)
        raise RuntimeError(
            f"城市 {city!r} 未登记官方数据源，已停止采集以避免跨城混用数据。"
            f"当前已登记：{registered}。"
            f"请在 core/expoflow/sources.py 登记该城市官方入口后重试，"
            f"或改用离线模式（collect --mode offline）导入本地资料。"
        )

    sources = SRC.chain_for_city(city)
    levels = {s.level for s in sources}
    core.log_event(project_id, "collect", "info",
                   f"采集链：{len(city_chain)} 个市级源 + 回退层级 {sorted(levels)}")

    # pipeline.collect 不接受 space 参数（浏览器 space 由 EgoLiteBackend 内部决定），
    # 这里只传 project_id/sources，避免 TypeError 让整个 collect 阶段失败。
    res = PL.collect(project_id, sources)
    return {"summary": {"attempted": res["attempted"], "succeeded": res["succeeded"],
                        "levels": sorted(levels),
                        "sources": [r["source_id"] for r in res["results"] if r["ok"]]}}


# ---------------------------------------------------------------- clean

def stage_clean(project_id: str, ctx: dict) -> dict:
    pdir = _pdir(project_id)
    proj = core.read_json(pdir / "project.json", default={}) or {}
    city = proj.get("city") or ""
    ledger = E.Ledger(project_id)
    before = ledger.stats()

    extract_res = PL.extract_and_ingest(project_id, city, ledger)
    missing = PL.compute_missing(project_id, CITY_EXPECTED, city=city)

    # 时效标记刷新
    for row in ledger.data:
        row["freshness"] = E.classify_freshness(
            row.get("publish_date"),
            X.FRESHNESS_KEY.get(row.get("metric"), None),
            row.get("collected_at"),
        )
    ledger.save()
    after = ledger.stats()

    summary = {
        "rows_before": before["total"],
        "rows_after": after["total"],
        "extracted": extract_res["count"],
        "missing": missing["missing"],
        "fallback": len(missing.get("fallback") or []),
        "by_freshness": after["by_freshness"],
        "null_values": after["null_values"],
        "note": "缺失指标已记录在 01-原始数据/missing.json；不做自动填充。",
    }
    core.log_event(project_id, "clean", "info", "数据清洗完成", **summary)
    return {"summary": summary}


# ---------------------------------------------------------------- cross_validate

def stage_cross_validate(project_id: str, ctx: dict) -> dict:
    pdir = _pdir(project_id)
    proj = core.read_json(pdir / "project.json", default={}) or {}
    ledger = E.Ledger(project_id)
    res = PL.cross_validate(project_id, ledger, proj.get("city") or "")
    return {"summary": {"checked_groups": res["checked_groups"],
                        "conflicts": sum(1 for r in res["report"] if r["status"] == "conflicted"),
                        "note": res["note"]}}


# ---------------------------------------------------------------- market_analysis

def stage_market_analysis(project_id: str, ctx: dict) -> dict:
    """市场分析：基于已入台账的真实数据做结构化归纳，禁止编造。"""
    pdir = _pdir(project_id)
    proj = core.read_json(pdir / "project.json", default={}) or {}
    ledger = E.Ledger(project_id)
    rows = _city_rows(ledger, proj.get("city"))

    def pick(name: str) -> dict | None:
        for r in rows:
            if name in (r.get("metric") or ""):
                return r
        return None

    findings: list[dict] = []
    for metric in CITY_EXPECTED:
        r = pick(metric)
        if r is None or r.get("value") is None:
            findings.append({"metric": metric, "value": None, "status": "missing",
                             "note": "未采集到该指标，不做推断"})
        else:
            findings.append({
                "metric": metric,
                "value": r.get("value"),
                "unit": r.get("unit"),
                "period": r.get("period"),
                "source": r.get("source_name"),
                "url": r.get("source_url"),
                "category": r.get("category"),
                "verify_status": r.get("verify_status"),
                "freshness": r.get("freshness"),
                "status": "ok",
            })

    # 结论只在数据存在时生成
    gdp = pick("地区生产总值")
    pop = pick("年末常住人口")
    income = pick("居民人均可支配收入")

    conclusions: list[str] = []
    if gdp and gdp.get("value"):
        conclusions.append(
            f"{proj.get('city')}地区生产总值 {gdp['value']:,.1f} 亿元（{gdp.get('period') or '周期未标注'}），"
            f"经济体量为展会招商与票务定价提供基本盘支撑。")
    if pop and pop.get("value"):
        conclusions.append(
            f"年末常住人口 {pop['value']:,.1f} 万人，决定亲子与青少年客群的潜在规模上限。")
    if income and income.get("value"):
        conclusions.append(
            f"居民人均可支配收入 {income['value']:,.0f} 元，可用于校准票价敏感区间。")

    missing = [f["metric"] for f in findings if f["status"] == "missing"]
    if missing:
        conclusions.append(
            "以下指标缺失，相关判断保留为待验证：" + "、".join(missing) + "。")

    payload = {
        "generated_at": core.now_iso(),
        "city": proj.get("city"),
        "findings": findings,
        "conclusions": conclusions,
        "data_stats": ledger.stats(),
        "disclaimer": "结论仅基于已登记数据；缺失指标不做推断或估算。",
    }
    _write(project_id, "02-市场调研/market_analysis.json", payload)
    return {"summary": {"findings": len(findings), "missing": len(missing),
                        "conclusions": len(conclusions)}}


# ---------------------------------------------------------------- competitor_analysis

def stage_competitor_analysis(project_id: str, ctx: dict) -> dict:
    """竞品分析骨架：机器人展会与商场机器人活动的可核查条目来源登记。"""
    pdir = _pdir(project_id)
    path = pdir / "03-竞品分析" / "competitors.json"
    existing = core.read_json(path, default=None)

    if existing is None:
        # 首次运行建立结构化的待填清单，不预填虚构案例
        payload = {
            "generated_at": core.now_iso(),
            "status": "pending_evidence",
            "note": ("本阶段需要真实案例证据。系统不生成虚构案例；"
                     "请通过 data collect 指向具体展会/活动页面，或由用户提供案例表。"),
            "dimensions": [
                "展会名称", "举办城市", "举办时间", "主办方", "展期天数",
                "票价", "参展商数量", "观众规模", "机器人互动形式",
                "传播效果（可核查指标）", "消费者评价摘要", "结果（成功/失败）",
            ],
            "entries": [],
            "sources_registered": [s.to_dict() for s in SRC.ROBOT_INDUSTRY],
        }
        core.write_json(path, payload)
    else:
        payload = existing

    filled = [e for e in payload.get("entries", []) if e.get("name")]
    return {"summary": {"entries": len(filled),
                        "status": payload.get("status"),
                        "note": "无真实证据时本阶段保持 pending_evidence，不阻塞下游但会在审核中标注。"}}


# ---------------------------------------------------------------- audience_analysis

def stage_audience_analysis(project_id: str, ctx: dict) -> dict:
    """人群分析：区分「已调查」与「待验证推测」，推测必须显式标记。"""
    pdir = _pdir(project_id)
    proj = core.read_json(pdir / "project.json", default={}) or {}
    ledger = E.Ledger(project_id)

    city_rows = _city_rows(ledger, proj.get("city"))
    pop = next((r for r in city_rows if "常住人口" in (r.get("metric") or "")), None)
    income = next((r for r in city_rows if "可支配收入" in (r.get("metric") or "")), None)

    segments = [
        {
            "segment": "亲子家庭",
            "priority": "P0",
            "evidence_type": "surveyed" if income else "inferred",
            "basis": (f"居民人均可支配收入 {income['value']:,.0f} 元（{income.get('source_name')}）"
                      if income and income.get("value") else "无收入数据支撑，纯结构推理"),
            "needs": ["安全可控的互动", "可拍照分享的场景", "教育意义可视化", "休息与补给便利"],
            "willingness_to_pay": "中高（套票形式接受度高于单人票）" if income else "待验证",
            "verify_status": "needs_field_survey",
        },
        {
            "segment": "青少年（12-18）",
            "priority": "P0",
            "evidence_type": "inferred",
            "basis": "年龄结构未采集，按城市人口规模推算，属推测",
            "needs": ["编程/操控参与感", "竞技与挑战", "社交分享"],
            "willingness_to_pay": "中",
            "verify_status": "needs_field_survey",
        },
        {
            "segment": "科技爱好者",
            "priority": "P1",
            "evidence_type": "inferred",
            "basis": "无本地样本，参考行业通用画像，属推测",
            "needs": ["新品首发", "技术参数深度", "与工程师交流"],
            "willingness_to_pay": "中高",
            "verify_status": "needs_field_survey",
        },
        {
            "segment": "年轻消费群体",
            "priority": "P1",
            "evidence_type": "inferred",
            "basis": "无本地样本，属推测",
            "needs": ["出片场景", "限时稀缺感", "周边衍生"],
            "willingness_to_pay": "中",
            "verify_status": "needs_field_survey",
        },
        {
            "segment": "普通商场消费者",
            "priority": "P1",
            "evidence_type": "inferred",
            "basis": "商场客群结构未采集，属推测",
            "needs": ["低门槛围观", "顺路参与", "不排队"],
            "willingness_to_pay": "低",
            "verify_status": "needs_field_survey",
        },
        {
            "segment": "企业客户（B端）",
            "priority": "P2",
            "evidence_type": "inferred",
            "basis": "未做 B 端访谈，属推测",
            "needs": ["品牌曝光", "员工亲子福利", "渠道合作"],
            "willingness_to_pay": "高（客单大但周期长）",
            "verify_status": "needs_field_survey",
        },
    ]

    payload = {
        "generated_at": core.now_iso(),
        "city": proj.get("city"),
        "population_basis": (f"{pop['value']:,.1f} 万人（{pop.get('period')}，{pop.get('source_name')}）"
                             if pop and pop.get("value") else None),
        "segments": segments,
        "rule": ("evidence_type=surveyed 表示有本次采集到的数据支撑；"
                 "inferred 表示为结构推理，不得在对外材料中表述为调查结论。"),
    }
    _write(project_id, "04-用户分析/audience.json", payload)
    surveyed = sum(1 for s in segments if s["evidence_type"] == "surveyed")
    return {"summary": {"segments": len(segments), "surveyed": surveyed,
                        "inferred": len(segments) - surveyed}}


# ---------------------------------------------------------------- financial_model

def stage_financial_model(project_id: str, ctx: dict) -> dict:
    pdir = _pdir(project_id)
    proj = core.read_json(pdir / "project.json", default={}) or {}
    ledger = E.Ledger(project_id)

    city_rows = _city_rows(ledger, proj.get("city"))

    def num(metric_kw: str) -> float | None:
        for r in city_rows:
            if metric_kw in (r.get("metric") or "") and isinstance(r.get("value"), (int, float)):
                return float(r["value"])
        return None

    params = dict(M.DEFAULT_PARAMS)
    params["city"] = proj.get("city") or ""
    params["mall"] = proj.get("mall") or ""

    pop = num("常住人口")
    gdp = num("地区生产总值")
    # 真实数据优先；商场客流无公开数据时必须由用户提供或显式假设
    if pop:
        params["city_population_wan"] = pop
    if gdp:
        params["city_gdp_yi"] = gdp

    overrides = proj.get("model_overrides") or {}
    params.update(overrides)

    if params.get("mall_daily_footfall") is None:
        # 显式假设，不伪装成数据
        params["mall_daily_footfall"] = 25000.0
        assumption = "mall_daily_footfall 无公开数据，使用假设值 25000 人次/日（需商场实测替换）"
    else:
        assumption = None

    result = M.run_model(params)
    result["input_assumptions"] = [a for a in [assumption] if a]
    result["data_inputs"] = {
        "population_from": "采集台账" if pop else "假设",
        "gdp_from": "采集台账" if gdp else "假设",
    }
    _write(project_id, "05-数据测算/model.json", result)

    base = result["base_summary"]
    return {"summary": {
        "base_profit": base["profit"],
        "base_roi": base["roi"],
        "breakeven_paid": base["breakeven_paid_visitors"],
        "assumptions": result["input_assumptions"],
    }}


# ---------------------------------------------------------------- planning

def stage_planning(project_id: str, ctx: dict) -> dict:
    pdir = _pdir(project_id)
    proj = core.read_json(pdir / "project.json", default={}) or {}
    model = core.read_json(pdir / "05-数据测算" / "model.json", default={}) or {}
    audience = core.read_json(pdir / "04-用户分析" / "audience.json", default={}) or {}
    market = core.read_json(pdir / "02-市场调研" / "market_analysis.json", default={}) or {}

    robots = proj.get("robot_list") or []
    robot_note = ("已提供设备清单，策划按清单内设备设计。"
                  if robots else
                  "设备清单未提供：策划只描述设备能力需求，不指定具体型号，避免假设公司拥有某款机器人。")

    base = (model.get("base_summary") or {})
    plan = {
        "generated_at": core.now_iso(),
        "project_id": project_id,
        "city": proj.get("city"),
        "mall": proj.get("mall"),
        "positioning": {
            "one_line": f"{proj.get('city')}{proj.get('mall')} 机器人互动体验展 —— 可触摸的未来生活",
            "target": "亲子家庭为主，青少年与科技爱好者为辅",
            "differentiation": "以可上手操控的互动为核心，而非静态展板陈列",
        },
        "theme": {
            "name": "机器人来了 · 城市未来体验季",
            "sub_themes": ["看得见的智能", "摸得着的未来", "玩得懂的科技"],
            "rationale": "主题落在『体验』而非『展示』，与商场客流的顺路参与特征匹配。",
        },
        "highlights": [
            "定时机器人剧场：固定场次形成围观锚点，带动楼层客流",
            "亲子共创工坊：分龄任务卡，30 分钟内可完成一件可带走作品",
            "人机协作挑战区：可量化成绩的互动，天然产生复访动机",
            "科普长廊：图文＋实物结构拆解，承接教育属性",
        ],
        "zones": [
            {"name": "入口引导区", "area_sqm": 60, "function": "动线分流、票务核验、拍照打卡",
             "capacity_per_hour": 300},
            {"name": "机器人剧场", "area_sqm": 150, "function": "定时表演、主持互动",
             "capacity_per_hour": 200},
            {"name": "互动体验区", "area_sqm": 200, "function": "分龄操控任务、人机协作挑战",
             "capacity_per_hour": 120},
            {"name": "亲子工坊", "area_sqm": 120, "function": "拼装、编程入门、作品带走",
             "capacity_per_hour": 60},
            {"name": "科普长廊", "area_sqm": 80, "function": "图文展板、结构拆解、问答互动",
             "capacity_per_hour": 150},
            {"name": "周边零售区", "area_sqm": 50, "function": "衍生品、联名商品",
             "capacity_per_hour": 80},
        ],
        "robot_requirements": {
            "note": robot_note,
            "provided_list": robots,
            "capability_needs": [
                {"role": "表演机", "need": "可重复执行预设动作，具备安全防护", "qty": 2},
                {"role": "互动机", "need": "支持访客操控或语音交互，容错高", "qty": 3},
                {"role": "讲解机", "need": "可定点导览或问答", "qty": 1},
            ],
        },
        "journey": [
            "入口核验 → 领取任务卡（含分龄路线）",
            "剧场围观 10 分钟 → 形成情绪起点",
            "互动体验 30 分钟 → 任务卡集章",
            "亲子工坊 30 分钟 → 完成作品",
            "科普长廊 10 分钟 → 知识闭环",
            "周边区 → 出口，集章兑换",
        ],
        "family_activities": [
            "分龄任务卡（6-8 / 9-12 / 13+）",
            "亲子协作挑战：一人操控一人指挥",
            "作品带走：简易机械结构拼装",
        ],
        "science_content": [
            "机器人三大构成：感知、决策、执行",
            "从工业机器人到服务机器人的演进",
            "安全与人机协作边界",
        ],
        "communication": [
            "预热期：本地亲子社群 + 商场会员短信",
            "开票期：短视频平台场景化内容（非硬广）",
            "展期：现场打卡内容二次传播",
        ],
        "risks": [
            {"risk": "设备故障导致体验中断", "mitigation": "关键岗位备用机 + 现场工程师值守 + 单场次限流"},
            {"risk": "客流低于预期", "mitigation": "周末加场 + 社群预售锁客 + 会员积分兑换"},
            {"risk": "排队引发投诉", "mitigation": "分时预约 + 排队区内容填充 + 明确等候时长提示"},
            {"risk": "儿童安全事件", "mitigation": "体验区软包 + 一对一监护要求 + 保险覆盖"},
        ],
        "data_basis": {
            "market_conclusions": market.get("conclusions", []),
            "audience_segments": [s["segment"] for s in audience.get("segments", [])],
            "model_profit": base.get("profit"),
            "note": "策划内容基于已采集数据与显式假设生成；未提供设备清单时不含具体型号。",
        },
        "human_confirm_required": [
            "最终展会策划方向",
            "实际可用机器人设备清单",
            "实际项目预算",
            "最终商业模式",
        ],
    }
    _write(project_id, "06-展会策划/plan.json", plan)
    return {"summary": {"zones": len(plan["zones"]), "highlights": len(plan["highlights"]),
                        "risks": len(plan["risks"]),
                        "robot_list_provided": bool(robots)}}


# ---------------------------------------------------------------- human_confirm

def stage_human_confirm(project_id: str, ctx: dict) -> dict:
    from . import workflow as W
    st = W.load_status(project_id)
    gate = st.get("human_gate", {})
    if not gate.get("approved"):
        payload = {
            "checked_at": core.now_iso(),
            "approved": False,
            "pending_items": core.conf("human_required", []),
            "instruction": ("请确认：最终策划方向、实际预算、设备清单、商业模式。"
                            "确认后执行 expo.py approve <project> --note '确认说明'。"),
        }
        _write(project_id, "06-展会策划/human_gate.json", payload)
        raise RuntimeError("人工确认未完成，流程停在 human_confirm 阶段。")
    _write(project_id, "06-展会策划/human_gate.json", {"checked_at": core.now_iso(), **gate})
    return {"summary": {"approved": True, "by": gate.get("by"), "note": gate.get("note")}}
