# -*- coding: utf-8 -*-
"""国内统计公报正文通用解析器。

设计背景（v0.2.0）：
不同城市统计公报的措辞差异很大，硬编码单一正则无法覆盖。实测差异示例：

    北京：年末全市常住人口[4]2180.0万人
    北京：全市人均地区生产总值为23.9万元
    广州：广州市实现地区生产总值（初步核算数）32039.46亿元
    广州：人均地区生产总值168279元        ← 单位是「元」不是「万元」
    苏州：全年实现地区生产总值27695.1亿元

本模块提供两件事：
1. **按章节切分正文**：公报普遍用「一、综合」「五、国内贸易」这类标题分段，
   先定位章节再抽取，可以显著减少跨段误匹配（例如把「社会消费品零售总额中，
   限额以上…」当成总额本身）。
2. **容错抽取**：允许指标名与数值之间出现脚注标记 `[4]`、括注 `（初步核算数）`、
   系词 `为/达到/约` 等；并对单位做统一换算（元↔万元、万亿↔亿）。

只依赖标准库。所有规则都以真实公报原文为依据，不做语义猜测。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable

NUM = r"(\d+(?:\.\d+)?)"

# ── 中文数字章节标题：「一、综合」「五、国内贸易」「十一、文化、旅游、卫生和体育」
# 这些公报常把标题与正文连排（「…圆满收官。一、综合初步核算，全年实现…」），
# 因此不能要求标题前必须是换行，句末标点或连续空白也可作为边界。
_SECTION_RE = re.compile(
    r"(?:^|[\n。；！？]|[ \t\u3000]{2,})\s*"
    r"([一二三四五六七八九十]{1,3})\s*[、.．]\s*"
    r"([^\n，。：；]{1,24})"
)

# 指标名与数值之间允许出现的“填充物”：
# 脚注 [4] / ［4］、括注 （初步核算数）、系词 为/达到/约/是、冒号、空白
_FILLER = (
    r"(?:\s|\[[^\]\n]{1,8}\]|［[^］\n]{1,8}］"
    r"|\([^)\n]{0,14}\)|（[^）\n]{0,14}）"
    r"|为|达到|约为|约|是|：|:)*"
)


@dataclass
class Section:
    """公报中的一个章节。"""

    index: str          # 汉字序号：一、二、三…
    title: str          # 标题原文（已去掉排版空白）
    text: str           # 该章节正文（含标题）

    @property
    def heading(self) -> str:
        return f"{self.index}、{self.title}" if self.index else self.title


@dataclass
class MetricSpec:
    """单个指标的抽取规则。

    sections:  优先在标题含这些关键词的章节里找；都没命中时回退全文。
    patterns:  指标名候选（正则片段，按优先级）。
    units:     别名 → 换算系数（换到 canonical_unit）。
    exclude_before: 匹配位置之前这么多字符内若出现这些词，则跳过该命中。
               用来排除限定语（例：北京「乡村休闲旅游接待游客」不是全市旅游）。
    """

    key: str
    label: str
    sections: list[str]
    patterns: list[str]
    canonical_unit: str
    units: dict[str, float]
    caliber: str = ""
    exclude_before: int = 0
    exclude_words: list[str] = field(default_factory=list)


def _unit_alt(units: dict[str, float]) -> str:
    # 长的单位放前面，避免「亿元」被「元」抢先匹配
    keys = sorted(units, key=len, reverse=True)
    return "(" + "|".join(re.escape(k) for k in keys) + ")"


def _build_regex(spec: MetricSpec) -> list[re.Pattern[str]]:
    unit_alt = _unit_alt(spec.units)
    out = []
    for pat in spec.patterns:
        out.append(re.compile(
            pat + _FILLER + NUM + r"\s*" + unit_alt
        ))
    return out


# ──────────────────────────────────────────────────────────────── 指标定义
# 章节关键词取自四城 + 苏州公报的实际标题用词，命中任一即可。
SECTION_CORE = ["综合"]
SECTION_CONSUMPTION = ["国内贸易", "市场消费", "消费", "贸易"]
SECTION_INDUSTRY = ["工业", "产业", "经济"]
SECTION_TOURISM = ["旅游", "文化", "服务"]
SECTION_PEOPLE = ["人民生活", "人民生活和社会保障", "社会保障", "居民生活"]

METRICS: list[MetricSpec] = [
    MetricSpec(
        key="gdp", label="地区生产总值", sections=SECTION_CORE,
        patterns=[r"地区生产总值", r"全市生产总值", r"地区生产总值（现价）"],
        canonical_unit="亿元", units={"万亿元": 10000.0, "亿元": 1.0},
        caliber="按当年价格计算，初步核算数",
    ),
    MetricSpec(
        key="gdp_growth", label="地区生产总值增速", sections=SECTION_CORE,
        patterns=[r"地区生产总值[^。；\n]{0,40}?比上年(?:同期)?增长",
                  r"地区生产总值[^。；\n]{0,60}?增长"],
        canonical_unit="%", units={"%": 1.0},
        caliber="按不变价格计算",
    ),
    MetricSpec(
        key="per_capita_gdp", label="人均地区生产总值", sections=SECTION_CORE,
        patterns=[r"人均地区生产总值"],
        canonical_unit="万元", units={"万美元": 1.0, "万元": 1.0, "元": 0.0001},
        caliber="按常住人口计算",
    ),
    MetricSpec(
        key="population", label="年末常住人口",
        sections=SECTION_CORE + ["人口"],
        patterns=[r"年末全市常住人口", r"年末常住人口", r"全市常住人口",
                  r"常住人口"],
        canonical_unit="万人", units={"万人": 1.0},
        caliber="常住人口口径",
    ),
    MetricSpec(
        key="retail_sales", label="社会消费品零售总额", sections=SECTION_CONSUMPTION,
        patterns=[r"社会消费品零售总额", r"社会消费品零售额"],
        canonical_unit="亿元", units={"万亿元": 10000.0, "亿元": 1.0},
        caliber="含批发零售住宿餐饮",
    ),
    MetricSpec(
        key="hotel_catering_value", label="住宿和餐饮业增加值", sections=SECTION_INDUSTRY,
        patterns=[r"住宿和餐饮业增加值", r"住宿餐饮业增加值"],
        canonical_unit="亿元", units={"亿元": 1.0},
        caliber="行业增加值口径",
    ),
    MetricSpec(
        key="hotel_catering_retail", label="住宿餐饮业零售额", sections=SECTION_CONSUMPTION,
        patterns=[r"住宿餐饮业零售额", r"住宿和餐饮业零售额"],
        canonical_unit="亿元", units={"亿元": 1.0},
        caliber="零售额口径",
    ),
    MetricSpec(
        key="tourism_visitors", label="接待游客", sections=SECTION_TOURISM,
        patterns=[r"旅游接待[总人]{1,4}数?", r"接待过夜旅游者",
                  r"(?:全年)?接待(?:国内外|国内)?游客"],
        canonical_unit="万人次", units={"万人次": 1.0},
        caliber="游客接待量口径",
        # 北京的「乡村休闲旅游接待游客」属乡村旅游，不是全市口径
        exclude_before=14,
        exclude_words=["乡村", "休闲", "入境", "过夜"],
    ),
    MetricSpec(
        key="tourism_revenue", label="旅游总收入", sections=SECTION_TOURISM,
        patterns=[r"文旅消费总额", r"旅游[总]{1,2}收入", r"国内旅游收入",
                  r"实现旅游收入"],
        canonical_unit="亿元", units={"亿元": 1.0},
        caliber="旅游/文旅消费口径",
        exclude_before=10,
        exclude_words=["乡村", "外汇"],
    ),
    MetricSpec(
        key="urban_income", label="居民人均可支配收入", sections=SECTION_PEOPLE,
        patterns=[r"全市居民人均可支配收入", r"全体居民人均可支配收入",
                  r"居民人均可支配收入", r"城镇居民人均可支配收入"],
        canonical_unit="元", units={"元": 1.0},
        caliber="全体居民口径（若原文为城镇口径会在 excerpt 中体现）",
    ),
    MetricSpec(
        key="exhibition", label="举办展览场次", sections=SECTION_TOURISM + SECTION_INDUSTRY,
        patterns=[r"举办(?:各类)?展览(?:及活动)?", r"共举办展览"],
        canonical_unit="场", units={"场": 1.0},
        caliber="会展业口径，各市统计方式不一",
        exclude_before=8,
        exclude_words=["国际展", "其中"],
    ),
]


# ──────────────────────────────────────────────────────────────── 切分
def split_sections(text: str) -> list[Section]:
    """按「一、综合」式标题切分正文。

    这些公报的标题常与正文连在一行（如「一、综合初步核算，全年…」），
    因此不能用「整行即标题」的方式判断，改为按标题模式定位后切片。
    """
    if not text:
        return []
    marks = list(_SECTION_RE.finditer(text))
    if not marks:
        return [Section(index="", title="全文", text=text)]

    out: list[Section] = []
    for i, m in enumerate(marks):
        start = m.start()
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        title_clean = re.sub(r"[\s\u3000]+", "", m.group(2))
        out.append(Section(index=m.group(1), title=title_clean,
                           text=text[start:end]))
    return out


def _candidate_scopes(sections: list[Section], spec: MetricSpec) -> list[str]:
    """按优先级给出候选文本段：先命中章节，再全文。"""
    scopes: list[str] = []
    if spec.sections:
        for s in sections:
            if any(k in s.title for k in spec.sections):
                scopes.append(s.text)
    # 去重保序
    seen, uniq = set(), []
    for s in scopes:
        if s not in seen:
            seen.add(s)
            uniq.append(s)
    uniq.append("\n".join(s.text for s in sections))  # 全文兜底
    return uniq


@dataclass
class Hit:
    key: str
    label: str
    value: float
    unit: str
    caliber: str
    excerpt: str
    raw_unit: str
    section: str = ""


def extract_metric(text: str, spec: MetricSpec,
                   sections: list[Section] | None = None) -> Hit | None:
    """在公报正文中抽取单个指标。抽不到返回 None（绝不猜值）。"""
    secs = sections if sections is not None else split_sections(text)
    regexes = _build_regex(spec)
    for scope in _candidate_scopes(secs, spec):
        for rx in regexes:
            for m in rx.finditer(scope):
                if _excluded(scope, m.start(), spec):
                    continue
                try:
                    value = float(m.group(1))
                except (IndexError, ValueError):
                    continue
                raw_unit = m.group(2)
                factor = spec.units.get(raw_unit, 1.0)
                value = value * factor
                # 排除明显不合逻辑的样本（例如把「增长5.4%」当成 GDP）
                if not _plausible(spec, value):
                    continue
                sec_title = ""
                for s in secs:
                    if scope == s.text:
                        sec_title = s.heading
                        break
                return Hit(
                    key=spec.key, label=spec.label, value=round(value, 4),
                    unit=spec.canonical_unit, caliber=spec.caliber,
                    excerpt=" ".join(m.group(0).split())[:160],
                    raw_unit=raw_unit, section=sec_title,
                )
    return None


def _excluded(scope: str, pos: int, spec: MetricSpec) -> bool:
    """命中点之前的窗口里若含限定词，则判为不适用。"""
    if not spec.exclude_words or spec.exclude_before <= 0:
        return False
    window = scope[max(0, pos - spec.exclude_before):pos]
    return any(w in window for w in spec.exclude_words)


_PLAUSIBLE_RANGE = {
    "gdp": (100.0, 200000.0),            # 亿元
    "gdp_growth": (-30.0, 30.0),         # %
    "per_capita_gdp": (0.5, 100.0),      # 万元
    "population": (10.0, 5000.0),        # 万人
    "retail_sales": (10.0, 100000.0),    # 亿元
    "hotel_catering_value": (0.1, 20000.0),
    "hotel_catering_retail": (0.1, 20000.0),
    "tourism_visitors": (1.0, 100000.0), # 万人次
    "tourism_revenue": (0.1, 100000.0),  # 亿元
    "urban_income": (1000.0, 500000.0),  # 元
    "exhibition": (0.0, 100000.0),
}


def _plausible(spec: MetricSpec, value: float) -> bool:
    lo, hi = _PLAUSIBLE_RANGE.get(spec.key, (float("-inf"), float("inf")))
    return lo <= value <= hi


def parse_metrics(text: str,
                  specs: Iterable[MetricSpec] | None = None) -> dict[str, Hit]:
    """一次性抽取全部指标，返回 {key: Hit}。"""
    secs = split_sections(text)
    out: dict[str, Hit] = {}
    for spec in (specs or METRICS):
        hit = extract_metric(text, spec, secs)
        if hit is not None:
            out[spec.key] = hit
    return out


def metric_spec(key: str) -> MetricSpec | None:
    for s in METRICS:
        if s.key == key:
            return s
    return None