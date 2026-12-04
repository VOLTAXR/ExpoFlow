# -*- coding: utf-8 -*-
"""商业测算引擎。

硬约束：
- 所有数值由 Python 计算，禁止语言模型口算。
- 输入参数与计算结果分离；参数全部来自 params.json 或显式入参。
- 三情景（保守/基准/乐观）在同一函数内遍历，保证口径一致。
- 每个关键指标带公式说明（trace），支持追溯。
- 参数缺失时抛错，不用 0 或猜测值糊过去。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict
from typing import Any

from . import paths as core


class ModelInputError(ValueError):
    """测算输入不满足要求。"""


# ---------------------------------------------------------------- 参数

DEFAULT_PARAMS: dict[str, Any] = {
    # 城市与商场基础
    "city": "",
    "mall": "",
    "city_population_wan": None,         # 万人
    "city_gdp_yi": None,                 # 亿元
    "mall_daily_footfall": None,         # 人次/日
    "mall_weekend_uplift": 1.35,         # 周末客流放大系数
    "event_days": 10,                    # 展期天数
    "weekend_days": 4,                   # 展期内周末天数
    "event_floor_traffic_share": 0.35,   # 展区所在楼层客流占比
    "zone_reach_rate": 0.35,             # 经过楼层客流的展区触达率
    "participate_rate": 0.18,            # 触达后参与率
    "pay_rate": 0.45,                    # 参与后付费转化率

    # 定价
    "ticket_price": 59.0,                # 元/张
    "family_ratio": 0.45,                # 亲子票占比
    "family_avg_ticket": 99.0,           # 亲子套票均价
    "merch_rate": 0.22,                  # 周边购买率
    "merch_avg": 45.0,                   # 周边客单价
    "vip_rate": 0.05,                    # 增值体验占比
    "vip_price": 128.0,                  # 增值体验价

    # 成本
    "venue_rent": 180000.0,              # 场地租金（元/展期）
    "decoration": 120000.0,              # 布展搭建
    "robot_rental": 150000.0,            # 机器人租赁
    "staff_cost": 80000.0,               # 人员
    "marketing": 60000.0,                # 市场推广
    "insurance": 15000.0,                # 保险
    "power_logistics": 25000.0,          # 电力物流
    "other_cost": 20000.0,               # 其他
    "per_visitor_cost": 3.5,             # 单人耗材/物料

    # 容量
    "zone_capacity_per_hour": 180,       # 展区每小时承载人次
    "operating_hours": 10,               # 每日开放小时
    "robot_reception_per_hour": 40,      # 单台机器人每小时接待
    "robot_count": 6,                    # 机器人台数

    # 其他收入
    "sponsor_income": 0.0,
    "govt_subsidy": 0.0,
}

REQUIRED_NON_NULL = [
    "city", "mall", "city_population_wan", "city_gdp_yi", "mall_daily_footfall",
]


@dataclass
class ScenarioResult:
    key: str
    label: str
    attendance: float
    paid_visitors: float
    revenue_ticket: float
    revenue_merch: float
    revenue_vip: float
    revenue_sponsor: float
    revenue_total: float
    cost_fixed: float
    cost_variable: float
    cost_total: float
    profit: float
    margin: float
    roi: float
    breakeven_paid_visitors: float
    capacity_utilization: float
    trace: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _require(params: dict) -> None:
    missing = [k for k in REQUIRED_NON_NULL if params.get(k) in (None, "")]
    if missing:
        raise ModelInputError(
            "测算参数缺失，拒绝用默认值/估算值替代：" + "、".join(missing)
            + "。请先补齐输入（城市人口、GDP、商场客流为硬性输入）。"
        )


def _safe_div(a: float, b: float) -> float:
    return a / b if b else float("inf") if a else 0.0


def compute_scenario(params: dict, scenario_key: str, overrides: dict) -> ScenarioResult:
    p = dict(params)
    p.update({k: v for k, v in overrides.items() if not k.startswith("label")})
    trace: list[dict] = []

    def rec(name: str, formula: str, value: float, unit: str = "") -> float:
        trace.append({"metric": name, "formula": formula, "value": round(float(value), 4), "unit": unit})
        return value

    # 1) 展期总客流
    daily = float(p["mall_daily_footfall"])
    weekend_uplift = float(p["mall_weekend_uplift"])
    weekend_days = float(p["weekend_days"])
    event_days = float(p["event_days"])
    weekday_days = event_days - weekend_days
    if weekday_days < 0:
        raise ModelInputError("weekend_days 不得大于 event_days")
    traffic = rec(
        "展期商场总客流",
        "平日客流×平日天数 + 平日客流×周末放大×周末天数",
        daily * weekday_days + daily * weekend_uplift * weekend_days, "人次",
    )

    # 2) 楼层客流
    floor_traffic = rec("展区楼层客流", "展期总客流×展区楼层客流占比",
                        traffic * float(p["event_floor_traffic_share"]), "人次")

    # 3) 触达 / 参与 / 付费
    reach = rec("展区触达人次", "楼层客流×展区触达率", floor_traffic * float(p["zone_reach_rate"]), "人次")
    participate = rec("参与人次", "触达人次×参与率", reach * float(p["participate_rate"]), "人次")
    paid = rec("付费人次", "参与人次×付费转化率", participate * float(p["pay_rate"]), "人次")

    # 4) 容量校验（不通过要显式报出来，不静默）
    capacity = rec("展区日容量",
                   "每小时承载×每日开放小时", float(p["zone_capacity_per_hour"]) * float(p["operating_hours"]), "人次/日")
    robot_capacity = rec("机器人日接待能力",
                         "单机每小时接待×台数×开放小时",
                         float(p["robot_reception_per_hour"]) * float(p["robot_count"]) * float(p["operating_hours"]),
                         "人次/日")
    daily_attendance = _safe_div(attendance_value := participate, event_days)
    rec("日均参与人次", "参与人次÷展期天数", daily_attendance, "人次/日")
    util = rec("展区容量利用率", "日均参与人次÷展区日容量", _safe_div(attendance_value / event_days, capacity), "比例")

    # 5) 收入
    paid_n = paid
    non_family = paid_n * (1 - float(p["family_ratio"]))
    family = paid_n * float(p["family_ratio"])
    rev_ticket = rec("门票收入",
                     "非亲子付费人次×单价 + 亲子付费人次×套票均价",
                     non_family * float(p["ticket_price"]) + family * float(p["family_avg_ticket"]), "元")
    rev_merch = rec("周边收入", "参与人次×购买率×客单价",
                    participate * float(p["merch_rate"]) * float(p["merch_avg"]), "元")
    rev_vip = rec("增值体验收入", "付费人次×增值占比×增值单价",
                  paid_n * float(p["vip_rate"]) * float(p["vip_price"]), "元")
    rev_sponsor = rec("赞助及其他收入", "赞助 + 补贴",
                      float(p.get("sponsor_income") or 0) + float(p.get("govt_subsidy") or 0), "元")
    rev_total = rec("收入合计", "门票+周边+增值+赞助", rev_ticket + rev_merch + rev_vip + rev_sponsor, "元")

    # 6) 成本
    fixed_keys = ["venue_rent", "decoration", "robot_rental", "staff_cost",
                  "marketing", "insurance", "power_logistics", "other_cost"]
    cost_fixed = rec("固定成本合计", "租金+搭建+设备+人员+推广+保险+电力物流+其他",
                     sum(float(p.get(k) or 0) for k in fixed_keys), "元")
    cost_var = rec("变动成本", "参与人次×单人耗材成本",
                   participate * float(p["per_visitor_cost"]), "元")
    cost_total = rec("成本合计", "固定+变动", cost_fixed + cost_var, "元")

    # 7) 盈亏
    profit = rec("税前利润", "收入合计-成本合计", rev_total - cost_total, "元")
    margin = rec("利润率", "税前利润÷收入合计", _safe_div(profit, rev_total), "比例")
    roi = rec("投资回报率", "税前利润÷成本合计", _safe_div(profit, cost_total), "比例")

    # 8) 盈亏平衡（按平均票价摊薄固定成本后的所需付费人次）
    avg_ticket = _safe_div(rev_ticket, paid_n) if paid_n else float(p["ticket_price"])
    per_head_contrib = (avg_ticket
                        + float(p["merch_rate"]) * float(p["merch_avg"]) / max(float(p["pay_rate"]), 1e-9)
                        + float(p["vip_rate"]) * float(p["vip_price"])
                        - float(p["per_visitor_cost"]))
    be = rec("盈亏平衡付费人次",
             "(固定成本-赞助补贴)÷单人边际贡献",
             _safe_div(cost_fixed - float(p.get("sponsor_income") or 0) - float(p.get("govt_subsidy") or 0),
                       per_head_contrib), "人次")

    return ScenarioResult(
        key=scenario_key,
        label=str(overrides.get("label", scenario_key)),
        attendance=round(attend_value := participate, 1),
        paid_visitors=round(paid_n, 1),
        revenue_ticket=round(rev_ticket, 2),
        revenue_merch=round(rev_merch, 2),
        revenue_vip=round(rev_vip, 2),
        revenue_sponsor=round(rev_sponsor, 2),
        revenue_total=round(rev_total, 2),
        cost_fixed=round(cost_fixed, 2),
        cost_variable=round(cost_var, 2),
        cost_total=round(cost_total, 2),
        profit=round(profit, 2),
        margin=round(margin, 4),
        roi=round(roi, 4),
        breakeven_paid_visitors=round(be, 1) if math.isfinite(be) else -1,
        capacity_utilization=round(util, 4),
        trace=trace,
    )


def run_model(params: dict) -> dict:
    _require(params)
    scen_conf = core.conf("scenarios", {})
    results: list[ScenarioResult] = []
    for key in ("conservative", "base", "optimistic"):
        cfg = scen_conf.get(key, {})
        overrides = dict(cfg)
        # 情景系数作用于参与率与付费率，其余参数保持一致
        base_participate = float(params["participate_rate"])
        base_pay = float(params["pay_rate"])
        overrides["participate_rate"] = base_participate * float(cfg.get("factor_attendance", 1.0))
        overrides["pay_rate"] = base_pay * float(cfg.get("factor_conversion", 1.0))
        results.append(compute_scenario(params, key, overrides))

    base = results[1]

    # 敏感性分析：对关键驱动因子做 ±20% 扫描
    sensitivity = []
    drivers = {
        "mall_daily_footfall": "商场日均客流",
        "zone_reach_rate": "展区触达率",
        "pay_rate": "付费转化率",
        "ticket_price": "门票单价",
        "venue_rent": "场地租金",
    }
    for key, label in drivers.items():
        row = {"driver": key, "label": label, "base_value": params.get(key)}
        for delta in (-0.2, -0.1, 0.0, 0.1, 0.2):
            p2 = dict(params)
            base_v = float(params[key])
            p2[key] = base_v * (1 + delta)
            r = compute_scenario(p2, "base", {"label": f"{delta:+.0%}"})
            row[f"{delta:+.0%}"] = round(r.profit, 2)
        # 利润对因子变化的最大波动
        vals = [row[f"{d:+.0%}"] for d in (-0.2, -0.1, 0.0, 0.1, 0.2)]
        row["swing"] = round(max(vals) - min(vals), 2)
        sensitivity.append(row)

    sensitivity.sort(key=lambda x: x["swing"], reverse=True)

    return {
        "schema": "ai-expo.model/1.0",
        "generated_at": core.now_iso(),
        "params": params,
        "scenarios": [r.to_dict() for r in results],
        "base_summary": {
            "profit": base.profit,
            "revenue_total": base.revenue_total,
            "cost_total": base.cost_total,
            "roi": base.roi,
            "margin": base.margin,
            # 参与/付费人次必须单列，否则下游报告只能拿到"盈亏平衡人次"，
            # 会把盈亏平衡数误当成预计参与人数展示。
            "attendance": base.attendance,
            "paid_visitors": base.paid_visitors,
            "breakeven_paid_visitors": base.breakeven_paid_visitors,
            "capacity_utilization": base.capacity_utilization,
        },
        "sensitivity": sensitivity,
        "assumptions": [
            "客流与转化参数为业务假设，需在采集到商场公开客流数据后复核",
            "票价与成本为方案假设值，实际以商务谈判为准",
            "未计入税费、折旧与总部摊销",
        ],
    }


def breakeven_scan(params: dict, driver: str, low: float, high: float, steps: int = 20) -> list[dict]:
    """单因子盈亏平衡扫描：找出利润转正的区间。"""
    if driver not in params:
        raise ModelInputError(f"未知驱动因子：{driver}")
    out = []
    for i in range(steps + 1):
        v = low + (high - low) * i / steps
        p2 = dict(params)
        p2[driver] = v
        r = compute_scenario(p2, "base", {"label": "scan"})
        out.append({"value": round(v, 4), "profit": round(r.profit, 2),
                    "paid": round(r.paid_visitors, 1), "roi": round(r.roi, 4)})
    return out


if __name__ == "__main__":
    import json

    demo = dict(DEFAULT_PARAMS)
    demo.update({"city": "苏州", "mall": "示例商场", "city_population_wan": 1295.8,
                 "city_gdp_yi": 27695.1, "mall_daily_footfall": 30000})
    print(json.dumps(run_model(demo), ensure_ascii=False, indent=2)[:2000])
