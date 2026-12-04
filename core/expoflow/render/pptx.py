# -*- coding: utf-8 -*-
"""PPT 策划案生成器：现代咨询公司汇报风格。

视觉规范（需求第十一阶段）：
- 主色白，辅助黑与蓝，红色仅用于风险提示。
- 真实数据 + 专业图表，不做装饰性图片堆叠。
- 每页信息克制，避免大段文字。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import (
    XL_CHART_TYPE,
    XL_LABEL_POSITION,
    XL_LEGEND_POSITION,
    XL_TICK_LABEL_POSITION,
)
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

from .. import paths as core
from .. import style as S
# 跨平台中文字体（运行时按平台选择，见 expoflow.style.font_chain）
FONT_CN = S.pick_cn_font()

SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)
MARGIN = Inches(0.6)


def _rgb(hex_str: str) -> RGBColor:
    return RGBColor.from_string(hex_str.replace("#", "").upper())


class Deck:
    def __init__(self, title: str, subtitle: str = "", simulated: bool = False):
        self.prs = Presentation()
        self.prs.slide_width = SLIDE_W
        self.prs.slide_height = SLIDE_H
        self.title_text = title
        self.subtitle = subtitle
        self.simulated = simulated
        self._blank = self.prs.slide_layouts[6]

    # -------------------------------------------------- 基础

    def _text(self, slide, left, top, width, height, text: str, size: int = 18,
              bold: bool = False, color: str = S.BLACK, align=PP_ALIGN.LEFT,
              anchor=MSO_ANCHOR.TOP, line_spacing: float = 1.2) -> Any:
        box = slide.shapes.add_textbox(left, top, width, height)
        tf = box.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = anchor
        tf.margin_left = 0
        tf.margin_right = 0
        tf.margin_top = 0
        tf.margin_bottom = 0
        lines = text.split("\n")
        for i, line in enumerate(lines):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = align
            p.line_spacing = line_spacing
            r = p.add_run()
            r.text = line
            r.font.size = Pt(size)
            r.font.bold = bold
            r.font.name = FONT_CN
            r.font.color.rgb = _rgb(color)
        return box

    def _bar(self, slide, left, top, width, height, color: str) -> Any:
        shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, left, top, width, height)
        shape.fill.solid()
        shape.fill.fore_color.rgb = _rgb(color)
        shape.line.fill.background()
        return shape

    def _footer(self, slide, page: int) -> None:
        self._text(slide, MARGIN, SLIDE_H - Inches(0.45), Inches(6), Inches(0.3),
                   f"{self.title_text}", size=9, color=S.GREY)
        self._text(slide, SLIDE_W - MARGIN - Inches(1.2), SLIDE_H - Inches(0.45),
                   Inches(1.2), Inches(0.3), f"{page:02d}", size=9, color=S.GREY,
                   align=PP_ALIGN.RIGHT)

    def _page(self, title: str, kicker: str | None = None) -> tuple[Any, int]:
        slide = self.prs.slides.add_slide(self._blank)
        self._page_no = getattr(self, "_page_no", 0) + 1
        # 顶部细线 + 标题
        self._bar(slide, MARGIN, Inches(0.5), Inches(0.12), Inches(0.42), S.BLUE)
        top = Inches(0.48)
        if kicker:
            self._text(slide, MARGIN + Inches(0.25), top, Inches(9), Inches(0.25),
                       kicker, size=10, color=S.BLUE, bold=True)
            top = Inches(0.75)
        self._text(slide, MARGIN + Inches(0.25), top, Inches(11.5), Inches(0.55),
                   title, size=26, bold=True, color=S.BLACK)
        if self.simulated:
            self._text(slide, SLIDE_W - MARGIN - Inches(2.4), Inches(0.35), Inches(2.4),
                       Inches(0.3), S.SIM_BANNER, size=9, bold=True, color=S.RED,
                       align=PP_ALIGN.RIGHT)
        self._footer(slide, self._page_no)
        return slide, self._page_no

    # -------------------------------------------------- 页面类型

    def cover(self, meta_lines: Sequence[str] = ()) -> None:
        slide = self.prs.slides.add_slide(self._blank)
        self._bar(slide, 0, 0, SLIDE_W, Inches(0.25), S.BLUE)
        self._text(slide, MARGIN, Inches(2.1), Inches(11.5), Inches(0.4),
                   "机器人展会策划方案", size=14, bold=True, color=S.BLUE)
        self._text(slide, MARGIN, Inches(2.6), Inches(11.5), Inches(1.6),
                   self.title_text, size=44, bold=True, color=S.BLACK, line_spacing=1.15)
        if self.subtitle:
            self._text(slide, MARGIN, Inches(4.3), Inches(11.5), Inches(0.5),
                       self.subtitle, size=18, color=S.GREY)
        y = Inches(5.4)
        for line in meta_lines:
            self._text(slide, MARGIN, y, Inches(11), Inches(0.3), line, size=11, color=S.GREY)
            y += Inches(0.32)
        if self.simulated:
            self._text(slide, MARGIN, SLIDE_H - Inches(0.9), Inches(8), Inches(0.3),
                       S.SIM_BANNER, size=12, bold=True, color=S.RED)
        self._bar(slide, 0, SLIDE_H - Inches(0.08), SLIDE_W, Inches(0.08), S.GREY_LIGHT)

    def section(self, number: str, title: str) -> None:
        slide = self.prs.slides.add_slide(self._blank)
        self._page_no = getattr(self, "_page_no", 0) + 1
        self._text(slide, MARGIN, Inches(2.6), Inches(2), Inches(1), number,
                   size=72, bold=True, color=S.BLUE_LIGHT)
        self._text(slide, MARGIN + Inches(1.6), Inches(2.9), Inches(9), Inches(0.8),
                   title, size=34, bold=True, color=S.BLACK)
        self._bar(slide, MARGIN + Inches(1.6), Inches(3.85), Inches(2.2), Inches(0.06), S.BLUE)
        self._footer(slide, self._page_no)

    def bullets(self, title: str, items: Sequence[str], kicker: str | None = None,
                note: str | None = None) -> None:
        slide, _ = self._page(title, kicker)
        y = Inches(1.55)
        for item in items:
            self._bar(slide, MARGIN, y + Inches(0.09), Inches(0.1), Inches(0.1), S.BLUE)
            self._text(slide, MARGIN + Inches(0.3), y, Inches(11.6), Inches(0.5),
                       item, size=15, color=S.BLACK, line_spacing=1.35)
            y += Inches(0.52)
            if y > SLIDE_H - Inches(1.6):
                break
        if note:
            self._text(slide, MARGIN, SLIDE_H - Inches(1.1), Inches(11.6), Inches(0.5),
                       note, size=10, color=S.GREY)

    def kpi_row(self, title: str, kpis: Sequence[tuple[str, str, str]],
                kicker: str | None = None, note: str | None = None) -> None:
        """kpis: [(数值, 标签, 说明)]"""
        slide, _ = self._page(title, kicker)
        n = max(len(kpis), 1)
        total_w = SLIDE_W - MARGIN * 2
        gap = Inches(0.25)
        card_w = int((total_w - gap * (n - 1)) / n)
        x = MARGIN
        for value, label, hint in kpis:
            self._bar(slide, x, Inches(1.7), card_w, Inches(0.05), S.BLUE)
            self._text(slide, x, Inches(1.95), card_w, Inches(0.8), value,
                       size=36, bold=True, color=S.BLACK)
            self._text(slide, x, Inches(2.85), card_w, Inches(0.4), label,
                       size=13, bold=True, color=S.BLUE)
            self._text(slide, x, Inches(3.25), card_w, Inches(1.2), hint,
                       size=10, color=S.GREY, line_spacing=1.3)
            x += card_w + gap
        if note:
            self._text(slide, MARGIN, SLIDE_H - Inches(1.2), Inches(11.6), Inches(0.6),
                       note, size=10, color=S.GREY)

    def two_col(self, title: str, left_title: str, left_items: Sequence[str],
                right_title: str, right_items: Sequence[str],
                kicker: str | None = None, risk: bool = False) -> None:
        slide, _ = self._page(title, kicker)
        col_w = Inches(6.0)
        for x, head, items, color in [
            (MARGIN, left_title, left_items, S.BLUE),
            (MARGIN + col_w + Inches(0.5), right_title, right_items,
             S.RED if risk else S.BLACK),
        ]:
            self._text(slide, x, Inches(1.5), col_w, Inches(0.4), head,
                       size=15, bold=True, color=color)
            self._bar(slide, x, Inches(1.95), col_w, Inches(0.03), S.GREY_LIGHT)
            y = Inches(2.12)
            for item in items:
                self._text(slide, x, y, col_w, Inches(0.7), "· " + item,
                           size=12, color=S.BLACK, line_spacing=1.3)
                y += Inches(0.62)
                if y > SLIDE_H - Inches(1.3):
                    break

    def table(self, title: str, headers: Sequence[str], rows: Sequence[Sequence[str]],
              kicker: str | None = None, col_widths: Sequence[float] | None = None,
              highlight_last_row: bool = False, risk_rows: Sequence[int] = ()) -> None:
        slide, _ = self._page(title, kicker)
        n_rows = len(rows) + 1
        n_cols = len(headers)
        total_w = SLIDE_W - MARGIN * 2
        if col_widths:
            widths = [Inches(w) for w in col_widths]
        else:
            widths = [int(total_w / n_cols)] * n_cols
        top = Inches(1.6)
        row_h = min(Inches(0.45), int((SLIDE_H - top - Inches(1.0)) / max(n_rows, 1)))

        # 表头
        x = MARGIN
        self._bar(slide, MARGIN, top, sum(widths), row_h, S.BLUE)
        for i, h in enumerate(headers):
            self._text(slide, x + Inches(0.1), top + Inches(0.08), widths[i] - Inches(0.15),
                       row_h, str(h), size=11, bold=True, color=S.WHITE)
            x += widths[i]

        y = top + row_h
        for ri, row in enumerate(rows):
            fill = S.GREY_BG if ri % 2 == 1 else S.WHITE
            if highlight_last_row and ri == len(rows) - 1:
                fill = "E8EEF7"
            self._bar(slide, MARGIN, y, sum(widths), row_h, fill)
            x = MARGIN
            for ci, cell in enumerate(row):
                if ci >= n_cols:
                    break
                color = S.RED if ri in risk_rows else S.BLACK
                self._text(slide, x + Inches(0.1), y + Inches(0.06),
                           widths[ci] - Inches(0.15), row_h,
                           "" if cell is None else str(cell), size=10, color=color)
                x += widths[ci]
            y += row_h

    def chart_bar(self, title: str, categories: Sequence[str], series: dict[str, Sequence[float]],
                  kicker: str | None = None, note: str | None = None,
                  number_format: str = "#,##0", horizontal: bool = False) -> None:
        slide, _ = self._page(title, kicker)
        data = CategoryChartData()
        data.categories = list(categories)
        for name, values in series.items():
            data.add_series(name, list(values))

        chart_type = XL_CHART_TYPE.BAR_CLUSTERED if horizontal else XL_CHART_TYPE.COLUMN_CLUSTERED
        gframe = slide.shapes.add_chart(
            chart_type, MARGIN, Inches(1.5), SLIDE_W - MARGIN * 2, Inches(5.0), data
        )
        chart = gframe.chart
        chart.has_legend = len(series) > 1
        if chart.has_legend:
            chart.legend.position = XL_LEGEND_POSITION.BOTTOM
            chart.legend.include_in_layout = False
            chart.legend.font.size = Pt(10)
            chart.legend.font.name = FONT_CN
        chart.font.name = FONT_CN
        chart.font.size = Pt(10)

        # 负值场景：默认坐标轴会把标签推到底部并压住柱体，
        # 这里显式设定最小值/最大值并给柱子留出数字空间。
        all_vals = [v for vals in series.values() for v in vals
                    if isinstance(v, (int, float))]
        has_negative = any(v < 0 for v in all_vals)
        has_positive = any(v > 0 for v in all_vals)

        plot = chart.plots[0]
        plot.gap_width = 60
        plot.has_data_labels = True
        dl = plot.data_labels
        dl.number_format = number_format
        dl.number_format_is_linked = False
        dl.font.size = Pt(9)

        va = chart.value_axis
        if all_vals:
            lo, hi = min(all_vals), max(all_vals)
            span = (hi - lo) or max(abs(hi), 1.0)
            # 给标签留 18% 余量，避免数字被裁或被柱体压住
            lo_pad = lo - span * 0.18 if lo < 0 else (0 if hi >= 0 else lo - span * 0.18)
            hi_pad = hi + span * 0.18 if hi > 0 else 0
            va.minimum_scale = lo_pad
            va.maximum_scale = hi_pad
            va.has_major_gridlines = True
            if has_negative and not has_positive:
                # 全为负值时，数据标签放在柱内侧下方，不会与坐标轴重叠
                dl.position = XL_LABEL_POSITION.INSIDE_END
            else:
                dl.position = XL_LABEL_POSITION.OUTSIDE_END
        else:
            va.has_major_gridlines = True

        dl.font.name = FONT_CN
        dl.font.color.rgb = _rgb(S.BLACK)
        for i, s in enumerate(chart.series):
            color = S.PALETTE[i % len(S.PALETTE)]
            # 负值柱默认可能被渲染器"反相"成白色（invertIfNegative），
            # 必须显式关闭，否则全是负数的图表看起来像空的。
            try:
                s.invert_if_negative = False
            except Exception:  # noqa: BLE001
                pass
            s.format.fill.solid()
            s.format.fill.fore_color.rgb = _rgb(color)
            s.format.line.color.rgb = _rgb(color)
        va.major_gridlines.format.line.color.rgb = _rgb("E5E5E5")
        va.tick_labels.number_format = number_format
        va.tick_labels.number_format_is_linked = False
        va.format.line.color.rgb = _rgb(S.GREY_LIGHT)
        ca = chart.category_axis
        ca.format.line.color.rgb = _rgb(S.GREY_LIGHT)
        # 全部为负值时，类别标签默认会贴在图内顶部与柱体重叠；
        # 显式放到坐标轴下方（low）。
        try:
            ca.tick_label_position = XL_TICK_LABEL_POSITION.LOW
        except Exception:  # noqa: BLE001
            pass
        if note:
            self._text(slide, MARGIN, SLIDE_H - Inches(0.95), Inches(11.6), Inches(0.5),
                       note, size=9, color=S.GREY)

    def risk(self, title: str, items: Sequence[tuple[str, str]]) -> None:
        """items: [(风险, 应对)]"""
        slide, _ = self._page(title, "风险与预案")
        y = Inches(1.55)
        for risk, mitigation in items:
            self._bar(slide, MARGIN, y, Inches(0.08), Inches(0.62), S.RED)
            self._text(slide, MARGIN + Inches(0.22), y, Inches(12), Inches(0.3),
                       "风险 · " + risk, size=12, bold=True, color=S.RED)
            self._text(slide, MARGIN + Inches(0.22), y + Inches(0.3), Inches(12), Inches(0.35),
                       "应对 · " + mitigation, size=11, color=S.BLACK)
            y += Inches(0.85)
            if y > SLIDE_H - Inches(1.2):
                break

    def closing(self, message: str, sub: str = "") -> None:
        slide = self.prs.slides.add_slide(self._blank)
        self._page_no = getattr(self, "_page_no", 0) + 1
        self._bar(slide, 0, 0, SLIDE_W, Inches(0.25), S.BLUE)
        self._text(slide, MARGIN, Inches(3.0), Inches(11.5), Inches(1.2),
                   message, size=34, bold=True, color=S.BLACK)
        if sub:
            self._text(slide, MARGIN, Inches(4.2), Inches(11.5), Inches(0.8),
                       sub, size=14, color=S.GREY)

    def save(self, path: str | Path) -> Path:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        self.prs.save(str(out))
        return out
