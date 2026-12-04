# -*- coding: utf-8 -*-
"""Excel 测算模型生成器。

硬性要求（需求第十一阶段）：
- 输入参数与计算公式分离：参数集中在“输入参数”表，其它表只引用它。
- 三种情景：保守 / 基准 / 乐观。
- 修改参数后自动重算：全部使用真实 Excel 公式，不写死数值。
- 关键指标可追溯：每个指标带公式说明列。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .. import paths as core
from .. import style as S
# 跨平台中文字体（运行时按平台选择，见 expoflow.style.font_chain）
FONT_CN = S.pick_cn_font()

HEADER_FILL = PatternFill("solid", fgColor=S.BLUE)
HEADER_FONT = Font(name=FONT_CN, color="FFFFFF", bold=True, size=10)
TITLE_FONT = Font(name=FONT_CN, bold=True, size=14, color=S.BLACK)
SUB_FONT = Font(name=FONT_CN, bold=True, size=11, color=S.BLUE)
BODY_FONT = Font(name=FONT_CN, size=10)
NOTE_FONT = Font(name=FONT_CN, size=9, color=S.GREY)
RISK_FONT = Font(name=FONT_CN, size=10, color=S.RED, bold=True)
THIN = Side(style="thin", color=S.GREY_LIGHT)
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
INPUT_FILL = PatternFill("solid", fgColor="FFF2CC")
RESULT_FILL = PatternFill("solid", fgColor="E8EEF7")

# 指标顺序（同时决定行号）
METRICS: list[tuple[str, str, str]] = [
    ("total_traffic", "展期商场总客流", "平日客流×平日天数＋平日客流×周末放大×周末天数"),
    ("floor_traffic", "展区楼层客流", "展期总客流×展区楼层客流占比"),
    ("reach", "展区触达人次", "楼层客流×展区触达率"),
    ("participate", "参与人次", "触达人次×参与率×情景参与系数"),
    ("paid", "付费人次", "参与人次×付费率×情景付费系数"),
    ("zone_capacity", "展区日容量", "每小时承载×每日开放小时"),
    ("robot_capacity", "机器人日接待能力", "单机每小时接待×台数×开放小时"),
    ("utilization", "展区容量利用率", "（参与人次÷展期天数）÷展区日容量"),
    ("robot_utilization", "机器人接待负荷率", "（参与人次÷展期天数）÷机器人日接待能力"),
    ("rev_ticket", "门票收入", "付费人次×(1−亲子占比)×单价＋付费人次×亲子占比×套票均价"),
    ("rev_merch", "周边收入", "参与人次×周边购买率×周边客单价"),
    ("rev_vip", "增值体验收入", "付费人次×增值占比×增值单价"),
    ("rev_sponsor", "赞助及补贴收入", "赞助收入＋政府补贴"),
    ("rev_total", "收入合计", "门票＋周边＋增值＋赞助"),
    ("cost_fixed", "固定成本", "租金＋搭建＋设备＋人员＋推广＋保险＋电力物流＋其他"),
    ("cost_var", "变动成本", "参与人次×单人耗材成本"),
    ("cost_total", "成本合计", "固定成本＋变动成本"),
    ("profit", "税前利润", "收入合计－成本合计"),
    ("margin", "利润率", "税前利润÷收入合计"),
    ("roi", "投资回报率", "税前利润÷成本合计"),
    ("breakeven", "盈亏平衡付费人次", "(固定成本−赞助−补贴)÷单人边际贡献"),
]


class ExcelModel:
    def __init__(self, title: str, params: dict, simulated: bool = False):
        self.wb = Workbook()
        self.title = title
        self.params = dict(params)
        self.simulated = simulated
        self.param_cells: dict[str, str] = {}
        if "Sheet" in self.wb.sheetnames:
            del self.wb["Sheet"]
        self._sheet_inputs()
        self._sheet_scenarios()
        self._sheet_sensitivity()

    # -------------------------------------------------- 通用

    def _style_header(self, ws, row: int, ncols: int) -> None:
        for c in range(1, ncols + 1):
            cell = ws.cell(row=row, column=c)
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = BORDER

    def _title_block(self, ws, title: str, ncols: int, note: str | None = None) -> int:
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
        cell = ws.cell(row=1, column=1, value=title)
        cell.font = TITLE_FONT
        cell.alignment = Alignment(horizontal="left", vertical="center")
        ws.row_dimensions[1].height = 26
        r = 2
        if self.simulated:
            ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=ncols)
            c = ws.cell(row=2, column=1, value=S.SIM_BANNER)
            c.font = RISK_FONT
            r = 3
        if note:
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=ncols)
            c = ws.cell(row=r, column=1, value=note)
            c.font = NOTE_FONT
            c.alignment = Alignment(wrap_text=True)
            r += 1
        return r + 1

    # -------------------------------------------------- 输入参数

    def _sheet_inputs(self) -> None:
        ws = self.wb.create_sheet("输入参数")
        for col, w in (("A", 26), ("B", 14), ("C", 12), ("D", 56)):
            ws.column_dimensions[col].width = w

        row = self._title_block(
            ws, "输入参数（可编辑区）", 4,
            "黄色单元格为可改参数；修改后“情景测算”与“敏感性分析”自动重算。"
            "说明列解释口径与来源要求。"
        )
        for i, h in enumerate(["参数名", "取值", "单位", "说明 / 数据来源"], start=1):
            ws.cell(row=row, column=i, value=h)
        self._style_header(ws, row, 4)
        row += 1

        groups = [
            ("一、项目基础", ["city", "mall", "event_days", "weekend_days"]),
            ("二、城市与商场客流", ["city_population_wan", "city_gdp_yi", "mall_daily_footfall",
                                    "mall_weekend_uplift", "event_floor_traffic_share"]),
            ("三、转化漏斗", ["zone_reach_rate", "participate_rate", "pay_rate"]),
            ("四、定价", ["ticket_price", "family_ratio", "family_avg_ticket",
                          "merch_rate", "merch_avg", "vip_rate", "vip_price"]),
            ("五、成本", ["venue_rent", "decoration", "robot_rental", "staff_cost",
                          "marketing", "insurance", "power_logistics", "other_cost",
                          "per_visitor_cost"]),
            ("六、承载能力", ["zone_capacity_per_hour", "operating_hours",
                              "robot_reception_per_hour", "robot_count"]),
            ("七、其他收入", ["sponsor_income", "govt_subsidy"]),
        ]

        for group_name, keys in groups:
            ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=4)
            c = ws.cell(row=row, column=1, value=group_name)
            c.font = SUB_FONT
            ws.row_dimensions[row].height = 20
            row += 1
            for k in keys:
                label, unit, note = PARAM_META.get(k, (k, "", ""))
                ws.cell(row=row, column=1, value=label).font = BODY_FONT
                val = self.params.get(k)
                vcell = ws.cell(row=row, column=2, value=val)
                vcell.fill = INPUT_FILL
                vcell.font = BODY_FONT
                vcell.border = BORDER
                vcell.alignment = Alignment(horizontal="right")
                if isinstance(val, float) and 0 < val < 1:
                    vcell.number_format = "0.0%"
                elif isinstance(val, (int, float)) and not isinstance(val, bool):
                    vcell.number_format = "#,##0.00"
                ws.cell(row=row, column=3, value=unit).font = NOTE_FONT
                n = ws.cell(row=row, column=4, value=note)
                n.font = NOTE_FONT
                n.alignment = Alignment(wrap_text=True, vertical="center")
                self.param_cells[k] = f"'输入参数'!$B${row}"
                row += 1

        ws.freeze_panes = ws.cell(row=4 if not self.simulated else 5, column=1)
        ws.sheet_view.showGridLines = False

    # -------------------------------------------------- 情景表

    def _sheet_scenarios(self) -> None:
        ws = self.wb.create_sheet("情景测算")
        for i, w in enumerate([5, 24, 16, 16, 16, 58], start=1):
            ws.column_dimensions[get_column_letter(i)].width = w

        row = self._title_block(
            ws, "三情景商业测算", 6,
            "全部结果为 Excel 公式，随“输入参数”变化自动更新。保守/乐观通过情景系数作用于参与率与付费率。"
        )

        # 情景系数块
        ws.cell(row=row, column=1, value="#").font = HEADER_FONT
        ws.cell(row=row, column=2, value="情景").font = HEADER_FONT
        ws.cell(row=row, column=3, value="参与系数").font = HEADER_FONT
        ws.cell(row=row, column=4, value="付费系数").font = HEADER_FONT
        self._style_header(ws, row, 4)
        row += 1

        scen = core.conf("scenarios", {})
        factor_row: dict[str, int] = {}
        for key, label, fa, fc in [
            ("conservative", "保守", 0.75, 0.80),
            ("base", "基准", 1.00, 1.00),
            ("optimistic", "乐观", 1.20, 1.15),
        ]:
            cfg = scen.get(key, {})
            ws.cell(row=row, column=2, value=label).font = BODY_FONT
            c2 = ws.cell(row=row, column=3, value=cfg.get("factor_attendance", fa))
            c3 = ws.cell(row=row, column=4, value=cfg.get("factor_conversion", fc))
            for c in (c2, c3):
                c.fill = INPUT_FILL
                c.font = BODY_FONT
                c.border = BORDER
                c.number_format = "0.00"
            factor_row[key] = row
            row += 1

        row += 1
        header_row = row
        for i, h in enumerate(["#", "指标", "保守", "基准", "乐观", "计算公式 / 口径"], start=1):
            ws.cell(row=header_row, column=i, value=h)
        self._style_header(ws, header_row, 6)
        row = header_row + 1

        # 先算出每行的绝对行号
        metric_row: dict[str, int] = {}
        for i, (key, _name, _note) in enumerate(METRICS):
            metric_row[key] = row + i

        p = self.param_cells
        cols = {"conservative": "C", "base": "D", "optimistic": "E"}

        def L(key: str) -> str:
            return p[key]

        def R(mkey: str) -> int:
            return metric_row[mkey]

        def formula(gen, col: str, scen_key: str) -> str:
            return gen(col, scen_key)

        f_ratio = lambda sk: f"$C${factor_row[sk]}"
        f_conv = lambda sk: f"$D${factor_row[sk]}"

        builders = {
            "total_traffic": lambda c, sk: (
                f"={L('mall_daily_footfall')}*({L('event_days')}-{L('weekend_days')})"
                f"+{L('mall_daily_footfall')}*{L('mall_weekend_uplift')}*{L('weekend_days')}"),
            "floor_traffic": lambda c, sk: f"={c}{R('total_traffic')}*{L('event_floor_traffic_share')}",
            "reach": lambda c, sk: f"={c}{R('floor_traffic')}*{L('zone_reach_rate')}",
            "participate": lambda c, sk: f"={c}{R('reach')}*{L('participate_rate')}*{f_ratio(sk)}",
            "paid": lambda c, sk: f"={c}{R('participate')}*{L('pay_rate')}*{f_conv(sk)}",
            "zone_capacity": lambda c, sk: f"={L('zone_capacity_per_hour')}*{L('operating_hours')}",
            "robot_capacity": lambda c, sk: (
                f"={L('robot_reception_per_hour')}*{L('robot_count')}*{L('operating_hours')}"),
            "utilization": lambda c, sk: (
                f"=IF({c}{R('zone_capacity')}=0,0,({c}{R('participate')}/{L('event_days')})/{c}{R('zone_capacity')})"),
            "robot_utilization": lambda c, sk: (
                f"=IF({c}{R('robot_capacity')}=0,0,({c}{R('participate')}/{L('event_days')})/{c}{R('robot_capacity')})"),
            "rev_ticket": lambda c, sk: (
                f"={c}{R('paid')}*(1-{L('family_ratio')})*{L('ticket_price')}"
                f"+{c}{R('paid')}*{L('family_ratio')}*{L('family_avg_ticket')}"),
            "rev_merch": lambda c, sk: f"={c}{R('participate')}*{L('merch_rate')}*{L('merch_avg')}",
            "rev_vip": lambda c, sk: f"={c}{R('paid')}*{L('vip_rate')}*{L('vip_price')}",
            "rev_sponsor": lambda c, sk: f"={L('sponsor_income')}+{L('govt_subsidy')}",
            "rev_total": lambda c, sk: (
                f"=SUM({c}{R('rev_ticket')}:{c}{R('rev_sponsor')})"),
            "cost_fixed": lambda c, sk: "=" + "+".join(
                [L(x) for x in ["venue_rent", "decoration", "robot_rental", "staff_cost",
                                "marketing", "insurance", "power_logistics", "other_cost"]]),
            "cost_var": lambda c, sk: f"={c}{R('participate')}*{L('per_visitor_cost')}",
            "cost_total": lambda c, sk: f"={c}{R('cost_fixed')}+{c}{R('cost_var')}",
            "profit": lambda c, sk: f"={c}{R('rev_total')}-{c}{R('cost_total')}",
            "margin": lambda c, sk: (
                f"=IF({c}{R('rev_total')}=0,0,{c}{R('profit')}/{c}{R('rev_total')})"),
            "roi": lambda c, sk: (
                f"=IF({c}{R('cost_total')}=0,0,{c}{R('profit')}/{c}{R('cost_total')})"),
            "breakeven": lambda c, sk: (
                f"=IFERROR(({c}{R('cost_fixed')}-{L('sponsor_income')}-{L('govt_subsidy')})/"
                f"IF({c}{R('paid')}=0,1,({c}{R('rev_ticket')}/{c}{R('paid')}"
                # 情景付费系数必须参与，否则三个情景会算出一个相同的盈亏平衡点，
                # 与 Python 引擎结果不一致（py: pay_rate 会被情景系数缩放）。
                f"+{L('merch_rate')}*{L('merch_avg')}/MAX({L('pay_rate')}*{f_conv(sk)},0.0001)"
                f"+{L('vip_rate')}*{L('vip_price')}-{L('per_visitor_cost')})),0)"),
        }

        pct_keys = {"utilization", "robot_utilization", "margin", "roi"}

        for i, (key, name, note) in enumerate(METRICS, start=1):
            r = metric_row[key]
            ws.cell(row=r, column=1, value=i).font = NOTE_FONT
            ws.cell(row=r, column=2, value=name).font = BODY_FONT
            for sk, col_letter in cols.items():
                f = builders[key](col_letter, sk)
                cell = ws[f"{col_letter}{r}"]
                cell.value = f
                cell.number_format = "0.0%" if key in pct_keys else "#,##0"
                cell.font = BODY_FONT
                cell.fill = RESULT_FILL
                cell.border = BORDER
                cell.alignment = Alignment(horizontal="right")
            n = ws.cell(row=r, column=6, value=note)
            n.font = NOTE_FONT
            n.alignment = Alignment(wrap_text=True, vertical="center")

        # 盈亏结论行
        r_end = metric_row["breakeven"] + 2
        ws.cell(row=r_end, column=2, value="结论").font = SUB_FONT
        ws.cell(row=r_end, column=3, value=f'=IF(C{metric_row["profit"]}>=0,"盈利","亏损")').font = BODY_FONT
        ws.cell(row=r_end, column=4, value=f'=IF(D{metric_row["profit"]}>=0,"盈利","亏损")').font = BODY_FONT
        ws.cell(row=r_end, column=5, value=f'=IF(E{metric_row["profit"]}>=0,"盈利","亏损")').font = BODY_FONT
        ws.cell(row=r_end, column=6, value="根据税前利润符号自动判定").font = NOTE_FONT

        ws.freeze_panes = ws.cell(row=header_row + 1, column=1)
        ws.sheet_view.showGridLines = False
        self.scenario_sheet = ws
        self.metric_row = metric_row
        self.breakeven_note_row = r_end

    # -------------------------------------------------- 敏感性

    def _sheet_sensitivity(self) -> None:
        ws = self.wb.create_sheet("敏感性分析")
        for i, w in enumerate([5, 26, 16, 15, 15, 15, 15, 15, 16], start=1):
            ws.column_dimensions[get_column_letter(i)].width = w

        row = self._title_block(
            ws, "敏感性分析（基准情景 · 税前利润，元）", 9,
            "驱动因子分别变动 ±10%/±20% 后观察税前利润。数值由 Python 测算引擎写入并标注为模型预测，"
            "不是历史事实。"
        )
        headers = ["#", "驱动因子", "基准值", "-20%", "-10%", "基准", "+10%", "+20%", "波动幅度"]
        for i, h in enumerate(headers, start=1):
            ws.cell(row=row, column=i, value=h)
        self._style_header(ws, row, len(headers))
        row += 1
        self.sens_header_row = row - 1
        self.sens_start_row = row

        drivers = [
            ("mall_daily_footfall", "商场日均客流"),
            ("zone_reach_rate", "展区触达率"),
            ("pay_rate", "付费转化率"),
            ("ticket_price", "门票单价"),
            ("venue_rent", "场地租金"),
        ]
        for idx, (k, label) in enumerate(drivers, start=1):
            r = row + idx - 1
            ws.cell(row=r, column=1, value=idx).font = NOTE_FONT
            ws.cell(row=r, column=2, value=label).font = BODY_FONT
            c = ws.cell(row=r, column=3, value=self.params.get(k))
            c.font = BODY_FONT
            c.border = BORDER
            c.number_format = "#,##0.00"
            for ci in range(4, 9):
                cell = ws.cell(row=r, column=ci)
                cell.font = BODY_FONT
                cell.border = BORDER
                cell.number_format = "#,##0"
                cell.fill = RESULT_FILL
            ws.cell(row=r, column=9,
                    value=f"=IF(COUNT(D{r}:H{r})=0,0,MAX(D{r}:H{r})-MIN(D{r}:H{r}))")
            ws.cell(row=r, column=9).number_format = "#,##0"
            ws.cell(row=r, column=9).font = BODY_FONT
            ws.cell(row=r, column=9).border = BORDER
        self.sens_last_row = row + len(drivers) - 1
        ws.sheet_view.showGridLines = False

    def fill_sensitivity(self, rows: list[dict]) -> None:
        """写入 Python 引擎算出的敏感性数值（基准参数下的绝对利润）。"""
        ws = self.wb["敏感性分析"]
        r = self.sens_start_row
        for item in rows:
            ws.cell(row=r, column=4, value=item.get("-20%"))
            ws.cell(row=r, column=5, value=item.get("-10%"))
            ws.cell(row=r, column=6, value=item.get("+0%"))
            ws.cell(row=r, column=7, value=item.get("+10%"))
            ws.cell(row=r, column=8, value=item.get("+20%"))
            r += 1

    # -------------------------------------------------- 数据台账

    def add_data_sheet(self, rows: list[dict]) -> None:
        ws = self.wb.create_sheet("数据来源")
        for i, w in enumerate([10, 24, 12, 8, 12, 12, 22, 42, 12, 16, 14], start=1):
            ws.column_dimensions[get_column_letter(i)].width = w
        row = self._title_block(ws, "数据来源台账", 11,
                                "原始链接可点击追溯；缺失值显示“—”，不做填充；分类与验证状态口径见 README。")
        headers = ["编号", "指标", "数值", "单位", "地区", "统计周期", "来源",
                   "原始链接", "发布日期", "分类", "验证状态"]
        for i, h in enumerate(headers, start=1):
            ws.cell(row=row, column=i, value=h)
        self._style_header(ws, row, len(headers))
        hdr = row
        row += 1
        for item in rows:
            ws.cell(row=row, column=1, value=item.get("data_id")).font = BODY_FONT
            ws.cell(row=row, column=2, value=item.get("metric")).font = BODY_FONT
            v = item.get("value")
            vc = ws.cell(row=row, column=3, value=(v if v is not None else "—"))
            vc.font = BODY_FONT
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                vc.number_format = "#,##0.##"
            ws.cell(row=row, column=4, value=item.get("unit") or "—").font = BODY_FONT
            ws.cell(row=row, column=5, value=item.get("region")).font = BODY_FONT
            ws.cell(row=row, column=6, value=item.get("period") or "未标注").font = BODY_FONT
            ws.cell(row=row, column=7, value=item.get("source_name")).font = BODY_FONT
            url = item.get("source_url") or ""
            uc = ws.cell(row=row, column=8, value=url)
            if url:
                uc.hyperlink = url
                uc.font = Font(name=FONT_CN, size=9, color="0563C1", underline="single")
            ws.cell(row=row, column=9, value=item.get("publish_date") or "未标注").font = BODY_FONT
            ws.cell(row=row, column=10,
                    value=S.CATEGORY_LABEL.get(item.get("category"), item.get("category"))).font = BODY_FONT
            ws.cell(row=row, column=11,
                    value=S.STATUS_LABEL.get(item.get("verify_status"), item.get("verify_status"))).font = BODY_FONT
            for c in range(1, len(headers) + 1):
                cell = ws.cell(row=row, column=c)
                cell.border = BORDER
                if c != 8:
                    cell.alignment = Alignment(wrap_text=(c in (2, 7)), vertical="center")
            row += 1
        ws.freeze_panes = ws.cell(row=hdr + 1, column=1)
        ws.sheet_view.showGridLines = False

    def add_notes_sheet(self, lines: list[str]) -> None:
        ws = self.wb.create_sheet("使用说明")
        for i, w in enumerate([4, 120], start=1):
            ws.column_dimensions[get_column_letter(i)].width = w
        row = self._title_block(ws, "模型使用说明", 2)
        for line in lines:
            ws.cell(row=row, column=2, value=line).font = BODY_FONT
            ws.cell(row=row, column=2).alignment = Alignment(wrap_text=True, vertical="top")
            row += 1
        ws.sheet_view.showGridLines = False

    def save(self, path: str | Path) -> Path:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        self.wb.save(str(out))
        return out


# 参数元信息（标签、单位、说明）
PARAM_META: dict[str, tuple[str, str, str]] = {
    "city": ("城市", "—", "项目所在城市"),
    "mall": ("商场", "—", "合作商场名称"),
    "event_days": ("展期天数", "天", "对公众开放的全部自然日"),
    "weekend_days": ("其中周末天数", "天", "展期内周六周日合计"),
    "city_population_wan": ("城市常住人口", "万人", "官方统计口径，来源见数据台账"),
    "city_gdp_yi": ("城市地区生产总值", "亿元", "官方统计口径"),
    "mall_daily_footfall": ("商场日均客流", "人次/日", "商场公开披露或现场实测；禁止编造内部经营数据"),
    "mall_weekend_uplift": ("周末客流放大系数", "倍", "周末客流÷平日客流"),
    "event_floor_traffic_share": ("展区楼层客流占比", "比例", "展区所在楼层客流÷商场总客流"),
    "zone_reach_rate": ("展区触达率", "比例", "经过展区并注意到的人数占比"),
    "participate_rate": ("参与率", "比例", "触达后实际参与的人数占比"),
    "pay_rate": ("付费转化率", "比例", "参与后付费的人数占比"),
    "ticket_price": ("单人门票价", "元", "标准单人票"),
    "family_ratio": ("亲子票占比", "比例", "付费人次中购买亲子套票的比例"),
    "family_avg_ticket": ("亲子套票均价", "元", "一大一小或两大一小套票均价"),
    "merch_rate": ("周边购买率", "比例", "参与人次中购买周边的比例"),
    "merch_avg": ("周边客单价", "元", "周边人均消费"),
    "vip_rate": ("增值体验占比", "比例", "付费人次中加购增值体验的比例"),
    "vip_price": ("增值体验价格", "元", "单次增值体验价"),
    "venue_rent": ("场地租金", "元", "展期整体租金"),
    "decoration": ("布展搭建", "元", "含设计、搭建、拆除"),
    "robot_rental": ("机器人租赁", "元", "设备租赁或折旧分摊"),
    "staff_cost": ("人员成本", "元", "含讲解、运营、安保"),
    "marketing": ("市场推广", "元", "线上投放与线下物料"),
    "insurance": ("保险", "元", "公众责任险等"),
    "power_logistics": ("电力物流", "元", "增容、运输、仓储"),
    "other_cost": ("其他成本", "元", "不可预见费用"),
    "per_visitor_cost": ("单人耗材成本", "元/人", "入场物料、体验耗材"),
    "zone_capacity_per_hour": ("展区每小时承载", "人次/小时", "动线与安全允许的上限"),
    "operating_hours": ("每日开放小时", "小时", "对公众开放时长"),
    "robot_reception_per_hour": ("单机每小时接待", "人次/小时", "单台机器人实际接待效率"),
    "robot_count": ("机器人在场台数", "台", "以实际设备清单为准，不得假设"),
    "sponsor_income": ("赞助收入", "元", "冠名与联合赞助"),
    "govt_subsidy": ("政府补贴", "元", "科技科普类补贴"),
}
