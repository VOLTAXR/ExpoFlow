# -*- coding: utf-8 -*-
"""Word 报告生成器：专业商业研究报告风格。

结构：封面 → 执行摘要 → 目录域 → 各章节 → 数据来源附录。
字体、字号、行距、表格样式统一由 expo_style 控制。
"""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor, Emu

from .. import paths as core
from .. import style as S

# 跨平台中文字体（运行时按平台选择，见 expoflow.style.font_chain）
FONT_CN = S.pick_cn_font()


def _set_cell_shading(cell, hex_color: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tcPr.append(shd)


def _set_table_borders(table, color: str = "BFBFBF", size: int = 4) -> None:
    tbl = table._tbl
    tblPr = tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), str(size))
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), color)
        borders.append(el)
    tblPr.append(borders)


def _cn_font(run, name: str = FONT_CN, size: float | None = None,
             bold: bool | None = None, color: str | None = None) -> None:
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def _add_page_number(section) -> None:
    footer = section.footer
    p = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    fldChar1 = OxmlElement("w:fldChar"); fldChar1.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText"); instr.set(qn("xml:space"), "preserve"); instr.text = "PAGE"
    fldChar2 = OxmlElement("w:fldChar"); fldChar2.set(qn("w:fldCharType"), "end")
    run._r.append(fldChar1); run._r.append(instr); run._r.append(fldChar2)
    _cn_font(run, size=9, color=S.GREY)


class WordReport:
    def __init__(self, title: str, subtitle: str = "", org: str = "AI-Expo 展会策划系统",
                 confidential: bool = True, simulated: bool = False):
        self.doc = Document()
        self.title = title
        self.subtitle = subtitle
        self.org = org
        self.simulated = simulated
        self._headings: list[tuple[int, str]] = []
        self._setup_base()
        self._cover(confidential)

    # -------------------------------------------------- 基础

    def _setup_base(self) -> None:
        doc = self.doc
        sec = doc.sections[0]
        sec.page_height = Cm(29.7)
        sec.page_width = Cm(21.0)
        sec.top_margin = Cm(2.54)
        sec.bottom_margin = Cm(2.54)
        sec.left_margin = Cm(3.17)
        sec.right_margin = Cm(3.17)

        normal = doc.styles["Normal"]
        normal.font.name = FONT_CN
        normal.font.size = Pt(10.5)
        normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT_CN)
        pf = normal.paragraph_format
        pf.line_spacing = 1.5
        pf.space_after = Pt(6)

        for i, (size, color, bold) in enumerate(
            [(16, S.BLUE, True), (14, S.BLACK, True), (12, S.BLACK, True), (11, S.BLACK, True)], start=1
        ):
            st = doc.styles[f"Heading {i}"]
            st.font.name = FONT_CN
            st.font.size = Pt(size)
            st.font.bold = bold
            st.font.color.rgb = RGBColor.from_string(color)
            st.element.rPr.rFonts.set(qn("w:eastAsia"), FONT_CN)
            st.paragraph_format.space_before = Pt(12 if i == 1 else 8)
            st.paragraph_format.space_after = Pt(6)
        _add_page_number(sec)

    def _cover(self, confidential: bool) -> None:
        doc = self.doc
        for _ in range(3):
            doc.add_paragraph()
        if self.simulated:
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(S.SIM_BANNER)
            _cn_font(r, size=12, bold=True, color=S.RED)
            doc.add_paragraph()

        # 长标题自动降字号，避免在 A4 版心里被折断成离谱的两行
        title_size = 26 if len(self.title) <= 20 else (22 if len(self.title) <= 26 else 19)
        p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(self.title); _cn_font(r, size=title_size, bold=True, color=S.BLACK)

        if self.subtitle:
            doc.add_paragraph()
            p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(self.subtitle); _cn_font(r, size=13, color=S.GREY)

        # 封面必须单页装下：正文段落之后留白靠段落间距，不用空段落堆高度
        for _ in range(4):
            doc.add_paragraph()

        p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(self.org); _cn_font(r, size=12, color=S.BLACK)

        p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        # 不要用 strftime("%Y年%m月")：Windows 上（py<3.13）strftime 会把格式串
        # 交给 C 库按 locale 编码，非 ASCII 字符直接抛 UnicodeEncodeError。
        _now = core.now_cst()
        r = p.add_run(f"{_now.year}年{_now.month:02d}月"); _cn_font(r, size=11, color=S.GREY)

        if confidential:
            p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run("内部资料 · 未经许可不得外传"); _cn_font(r, size=9, color=S.GREY)

        doc.add_page_break()

    # -------------------------------------------------- 组件

    def h1(self, text: str) -> None:
        self._headings.append((1, text))
        self.doc.add_heading(text, level=1)

    def _usable_width_cm(self) -> float:
        """版心可用宽度（页面宽度 − 左右页边距），单位 cm。"""
        sec = self.doc.sections[-1]
        return float((sec.page_width - sec.left_margin - sec.right_margin) / 360000.0)

    def h2(self, text: str) -> None:
        self._headings.append((2, text))
        self.doc.add_heading(text, level=2)

    def h3(self, text: str) -> None:
        self.doc.add_heading(text, level=3)

    def para(self, text: str, bold: bool = False, size: float = 10.5,
             color: str | None = None, indent: bool = True, align: str = "justify") -> None:
        p = self.doc.add_paragraph()
        if indent:
            p.paragraph_format.first_line_indent = Pt(21)
        p.alignment = {"justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
                       "center": WD_ALIGN_PARAGRAPH.CENTER,
                       "left": WD_ALIGN_PARAGRAPH.LEFT}[align]
        r = p.add_run(text)
        _cn_font(r, size=size, bold=bold, color=color)

    def bullet(self, text: str, level: int = 0) -> None:
        p = self.doc.add_paragraph(style="List Bullet" if level == 0 else "List Bullet 2")
        p.paragraph_format.line_spacing = 1.4
        r = p.add_run(text)
        _cn_font(r, size=10.5)

    def numbered(self, text: str) -> None:
        p = self.doc.add_paragraph(style="List Number")
        r = p.add_run(text)
        _cn_font(r, size=10.5)

    def callout(self, title: str, body: str, kind: str = "info") -> None:
        """结论框：蓝=信息，红=风险。"""
        color = S.RED if kind == "risk" else S.BLUE
        table = self.doc.add_table(rows=1, cols=1)
        table.autofit = True
        cell = table.cell(0, 0)
        _set_cell_shading(cell, "F7F9FC" if kind != "risk" else "FDF3F3")
        _set_table_borders(table, color=color, size=8)
        cell.text = ""
        p = cell.paragraphs[0]
        r = p.add_run(title); _cn_font(r, size=10.5, bold=True, color=color)
        p2 = cell.add_paragraph()
        r2 = p2.add_run(body); _cn_font(r2, size=10)
        self.doc.add_paragraph()

    def table(self, headers: list[str], rows: list[list[Any]],
              caption: str | None = None, widths: list[float] | None = None,
              align_right_cols: list[int] | None = None) -> None:
        if caption:
            p = self.doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(caption); _cn_font(r, size=9.5, bold=True, color=S.GREY)

        # 按可用版心宽度等比缩放列宽，避免表格超出页面被裁切。
        usable = self._usable_width_cm()
        col_widths = list(widths) if widths else None
        if col_widths:
            total = sum(w for w in col_widths if w)
            if total > usable and total > 0:
                factor = usable / total
                col_widths = [round(w * factor, 3) for w in col_widths]

        t = self.doc.add_table(rows=1, cols=len(headers))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        _set_table_borders(t)
        hdr = t.rows[0].cells
        for i, h in enumerate(headers):
            hdr[i].text = ""
            p = hdr[i].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(str(h)); _cn_font(r, size=9.5, bold=True, color="FFFFFF")
            _set_cell_shading(hdr[i], S.BLUE)

        for ri, row in enumerate(rows):
            cells = t.add_row().cells
            for ci, val in enumerate(row):
                if ci >= len(cells):
                    break
                cells[ci].text = ""
                p = cells[ci].paragraphs[0]
                ar = align_right_cols or []
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if ci in ar else WD_ALIGN_PARAGRAPH.LEFT
                r = p.add_run("" if val is None else str(val))
                _cn_font(r, size=9)
                if ri % 2 == 1:
                    _set_cell_shading(cells[ci], "F7F7F7")

        if col_widths:
            for i, w in enumerate(col_widths):
                if i < len(t.columns):
                    for cell in t.columns[i].cells:
                        cell.width = Cm(w)
        self.doc.add_paragraph()

    def figure(self, image_path: str | Path, caption: str | None = None, width_cm: float = 15.5) -> None:
        p = self.doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run().add_picture(str(image_path), width=Cm(width_cm))
        if caption:
            pc = self.doc.add_paragraph(); pc.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = pc.add_run(caption); _cn_font(r, size=9, color=S.GREY)

    def page_break(self) -> None:
        self.doc.add_page_break()

    def toc_placeholder(self) -> None:
        """写入目录页。

        结构上是一个真正的 Word TOC 域：
          begin/instrText/separate → （稍后回填的目录条目） → end
        条目放在 separate 与 end 之间，属于"域结果"，Word 里按 F9
        会正常刷新为带页码的目录，不会产生重复条目。
        无头环境算不出页码，因此先给出无页码的层级目录。
        """
        p = self.doc.add_paragraph()
        run = p.add_run()
        fld_begin = OxmlElement("w:fldChar")
        fld_begin.set(qn("w:fldCharType"), "begin")
        fld_begin.set(qn("w:dirty"), "true")
        instr = OxmlElement("w:instrText")
        instr.set(qn("xml:space"), "preserve")
        instr.text = r'TOC \o "1-3" \h \z \u'
        fld_sep = OxmlElement("w:fldChar")
        fld_sep.set(qn("w:fldCharType"), "separate")
        run._r.append(fld_begin)
        run._r.append(instr)
        run._r.append(fld_sep)
        # 立即收尾，让域成为空域；目录条目稍后插在它后面
        run_end = p.add_run()
        fld_end = OxmlElement("w:fldChar")
        fld_end.set(qn("w:fldCharType"), "end")
        run_end._r.append(fld_end)
        self._toc_anchor = p

    def _render_toc_entries(self) -> None:
        """把已收集的标题写成目录条目，紧跟在 TOC 域之后。

        条目放在域之外（域已用 separate/end 收尾），
        这样渲染器不会把它们套上灰色"域底纹"。
        """
        anchor = getattr(self, "_toc_anchor", None)
        if anchor is None:
            return
        cursor = anchor._p
        for level, text in [(lv, t) for lv, t in self._headings
                            if t.strip() not in ("目录", "Contents")]:
            p = self.doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.0 if level == 1 else 1.0)
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.line_spacing = 1.2
            r = p.add_run(text)
            _cn_font(r, size=11 if level == 1 else 10, bold=(level == 1),
                     color=S.BLACK if level == 1 else S.GREY)
            cursor.addnext(p._p)
            cursor = p._p

    def save(self, path: str | Path) -> Path:
        self._render_toc_entries()
        # 目录写完后分页，避免目录与正文挤在一起
        if getattr(self, "_toc_anchor", None) is not None:
            p = self.doc.add_paragraph()
            br = OxmlElement("w:br")
            br.set(qn("w:type"), "page")
            p.add_run()._r.append(br)
        return self.doc.save(str(path))


# ---------------------------------------------------------------- 数据来源附录

def append_sources(wr: WordReport, ledger_rows: list[dict]) -> None:
    wr.h1("附录：数据来源清单")
    wr.para("下表列出本报告引用的全部外部数据。数据编号可在项目 sources.json 中追溯"
            "到原始链接、发布日期与采集日期。标注“未标注发布日期”的条目，其时效需人工复核。")
    if not ledger_rows:
        wr.para("本次未登记外部数据。", color=S.RED)
        return
    headers = ["编号", "指标", "数值", "单位", "地区", "统计周期", "来源", "发布日期", "分类", "验证状态"]
    rows = []
    for r in ledger_rows:
        rows.append([
            r.get("data_id", ""),
            r.get("metric", ""),
            S.fmt_num(r.get("value"), 2) if isinstance(r.get("value"), (int, float)) else (r.get("value") or "—"),
            r.get("unit") or "—",
            r.get("region", ""),
            r.get("period") or "未标注",
            r.get("source_name", ""),
            r.get("publish_date") or "未标注",
            S.CATEGORY_LABEL.get(r.get("category", ""), r.get("category", "")),
            S.STATUS_LABEL.get(r.get("verify_status", ""), r.get("verify_status", "")),
        ])
    wr.table(headers, rows, caption="表 A-1 外部数据来源清单",
             widths=[1.6, 2.6, 1.8, 1.3, 1.6, 1.6, 2.4, 1.8, 1.8, 1.6])
    wr.para("数据分类口径：官方统计＝政府统计部门发布；企业公开披露＝企业自主公开信息；"
            "第三方研究＝行业机构/研究机构报告；用户提供＝委托方提供；模型预测＝本系统测算结果，"
            "不得作为历史事实引用；未验证信息＝单一来源且未交叉核验。", size=9, color=S.GREY)
