# -*- coding: utf-8 -*-
"""指标抽取器：从真实页面文本中抽取定量指标。

设计原则：
- 只抽取文中确实出现的数字，抽不到就返回 None（进缺失清单）。
- 每个抽取结果保留原文片段作为 excerpt，支持人工复核。
- 正则只覆盖统计公报常见表述，不做语义猜测。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

NUM = r"(\d+(?:\.\d+)?)"
PCT = r"(\d+(?:\.\d+)?)\s*%"


@dataclass
class Extracted:
    metric_key: str
    metric: str
    value: float | None
    unit: str | None
    period: str | None
    caliber: str | None
    excerpt: str
    confidence: str = "high"


def _find(patterns: list[str], text: str, flags: int = 0) -> tuple[float, str] | None:
    for pat in patterns:
        m = re.search(pat, text, flags)
        if m:
            try:
                val = float(m.group(1))
            except (IndexError, ValueError):
                continue
            return val, m.group(0)
    return None


# 报告期年份线索：统计公报/年鉴标题是权威口径。
# 页面抓取文本开头常带站点页头日期（例如「2026年12月4日 星期五」），
# 直接取第一个「20xx年」会把报告期错标成抓取当年，因此优先匹配标题。
_REPORT_YEAR_PATTERNS = [
    r"(20\d{2})\s*年国民经济和社会发展统计公报",
    r"(20\d{2})\s*年\s*[^\n]{0,20}统计公报",
    r"(20\d{2})\s*年(?:统计年鉴|年鉴)",
    r"(20\d{2})\s*年(?:第[一二三四1-4]季度|上半年|一季度|前三季度)",
]


def _year_of(text: str) -> str | None:
    """提取报告期年份。优先标题口径，回退时排除页头「YYYY年M月D日」。"""
    head = text[:4000]
    for pat in _REPORT_YEAR_PATTERNS:
        m = re.search(pat, head) or re.search(pat, text)
        if m:
            return m.group(1)
    # 回退：跳过「YYYY年M月D日」这类页头/发布日期
    for m in re.finditer(r"(20\d{2})\s*年", text):
        tail = text[m.end():m.end() + 8]
        if not re.match(r"\s*\d{1,2}\s*月", tail):
            return m.group(1)
    return None


# ---------------------------------------------------------------- 苏州 / 通用城市

def extract_gdp(text: str) -> Extracted | None:
    """地区生产总值。单位统一换算为亿元。"""
    hit = _find([
        r"地区生产总值\s*" + NUM + r"\s*亿元",
        r"实现地区生产总值\s*" + NUM + r"\s*亿元",
        r"全市地区生产总值[^0-9]{0,20}" + NUM + r"\s*亿元",
        r"地区生产总值[^0-9]{0,12}" + NUM + r"\s*万亿元",
    ], text)
    if not hit:
        return None
    val, snippet = hit
    unit = "亿元"
    if "万亿" in snippet:
        val = val * 10000
    return Extracted(
        metric_key="gdp", metric="地区生产总值", value=val, unit=unit,
        period=_period(text), caliber="按当年价格计算，初步核算数", excerpt=snippet[:120],
    )


def extract_gdp_growth(text: str) -> Extracted | None:
    hit = _find([
        r"地区生产总值[^。]{0,40}?比上年增长\s*" + PCT,
        r"地区生产总值[^。]{0,60}?增长\s*" + PCT,
    ], text)
    if not hit:
        return None
    val, snippet = hit
    return Extracted("gdp_growth", "地区生产总值增速", val, "%",
                     _period(text), "按不变价格计算", snippet[:120])


def extract_per_capita_gdp(text: str) -> Extracted | None:
    hit = _find([
        r"人均地区生产总值\s*" + NUM + r"\s*万元",
        r"人均GDP\s*" + NUM + r"\s*万元",
    ], text)
    if not hit:
        return None
    val, snippet = hit
    return Extracted("per_capita_gdp", "人均地区生产总值", val, "万元",
                     _period(text), "按常住人口计算", snippet[:120])


def extract_population(text: str) -> Extracted | None:
    """常住人口，单位万人。"""
    hit = _find([
        r"年末常住人口\s*" + NUM + r"\s*万人",
        r"常住人口\s*" + NUM + r"\s*万人",
        r"年末全市常住人口\s*" + NUM + r"\s*万人",
    ], text)
    if not hit:
        return None
    val, snippet = hit
    return Extracted("population", "年末常住人口", val, "万人",
                     _period(text), "常住人口口径", snippet[:120])


def extract_urban_income(text: str) -> Extracted | None:
    """城镇居民人均可支配收入，单位元。"""
    hit = _find([
        r"城镇居民人均可支配收入\s*" + NUM + r"\s*元",
        r"全体居民人均可支配收入\s*" + NUM + r"\s*元",
        r"居民人均可支配收入\s*" + NUM + r"\s*元",
    ], text)
    if not hit:
        return None
    val, snippet = hit
    caliber = "城镇居民口径" if "城镇" in snippet else "全体居民口径"
    return Extracted("urban_income", "居民人均可支配收入", val, "元",
                     _period(text), caliber, snippet[:120])


def extract_retail(text: str) -> Extracted | None:
    """社会消费品零售总额，单位亿元。"""
    hit = _find([
        r"社会消费品零售总额\s*" + NUM + r"\s*亿元",
        r"实现社会消费品零售总额\s*" + NUM + r"\s*亿元",
    ], text)
    if not hit:
        return None
    val, snippet = hit
    return Extracted("retail_sales", "社会消费品零售总额", val, "亿元",
                     _period(text), "含批发零售住宿餐饮", snippet[:120])


def extract_tourism(text: str) -> Extracted | None:
    """接待游客人次，单位万人次。"""
    hit = _find([
        r"接待[国內外内外]*游客\s*" + NUM + r"\s*万人次",
        r"旅游接待[总人]{1,4}数?\s*" + NUM + r"\s*万人次",
    ], text)
    if not hit:
        return None
    val, snippet = hit
    return Extracted("tourism_visitors", "接待游客", val, "万人次",
                     _period(text), "游客接待量口径", snippet[:120])


def extract_tourism_revenue(text: str) -> Extracted | None:
    hit = _find([
        r"旅游[总]{1,2}收入\s*" + NUM + r"\s*亿元",
        r"实现旅游收入\s*" + NUM + r"\s*亿元",
    ], text)
    if not hit:
        return None
    val, snippet = hit
    return Extracted("tourism_revenue", "旅游总收入", val, "亿元",
                     _period(text), "旅游总收入口径", snippet[:120])


def extract_industrial_output(text: str) -> Extracted | None:
    hit = _find([
        r"规模以上工业总产值\s*" + NUM + r"\s*亿元",
        r"规上工业总产值\s*" + NUM + r"\s*亿元",
    ], text)
    if not hit:
        return None
    val, snippet = hit
    return Extracted("industrial_output", "规模以上工业总产值", val, "亿元",
                     _period(text), "规模以上口径", snippet[:120])


def extract_robot_output_growth(text: str) -> Extracted | None:
    """工业机器人产量增速——机器人产业景气指标。"""
    hit = _find([
        r"工业机器人[^。]{0,30}?增长\s*" + PCT,
        r"工业机器人产量[^。]{0,20}?增长\s*" + PCT,
    ], text)
    if not hit:
        return None
    val, snippet = hit
    return Extracted("robot_output_growth", "工业机器人产量增速", val, "%",
                     _period(text), "产量同比增速", snippet[:160])


def _period(text: str) -> str | None:
    y = _year_of(text)
    return f"{y}年" if y else None


CITY_EXTRACTORS: list[Callable[[str], Extracted | None]] = [
    extract_gdp,
    extract_gdp_growth,
    extract_per_capita_gdp,
    extract_population,
    extract_urban_income,
    extract_retail,
    extract_tourism,
    extract_tourism_revenue,
    extract_industrial_output,
    extract_robot_output_growth,
]

# 中文指标名 -> 配置 freshness 键
FRESHNESS_KEY = {
    "population": "population_months",
    "gdp": "gdp_months",
    "gdp_growth": "gdp_months",
    "per_capita_gdp": "gdp_months",
    "urban_income": "income_months",
    "retail_sales": "consumption_months",
    "tourism_visitors": "default_months",
    "tourism_revenue": "default_months",
    "industrial_output": "default_months",
    "robot_output_growth": "robot_product_months",
}


def extract_city_metrics(text: str) -> list[Extracted]:
    """从统计公报正文抽取城市指标。

    v0.2.0 起委托给 `expoflow.bulletin` 的通用分段解析器：
    先按「一、综合」这类章节标题切分，再在对应章节内做容错抽取。
    这样同一套规则可以覆盖北京/上海/广州/深圳/苏州等不同措辞，
    而不是为每个城市写一份正则。
    """
    from . import bulletin as B

    out: list[Extracted] = []
    try:
        hits = B.parse_metrics(text)
    except Exception:  # noqa: BLE001 - 解析器异常不应让整条链路崩
        return out
    period = _period(text)
    for spec in B.METRICS:
        hit = hits.get(spec.key)
        if hit is None or hit.value is None:
            continue
        out.append(Extracted(
            metric_key=hit.key,
            metric=hit.label,
            value=hit.value,
            unit=hit.unit,
            period=period,
            caliber=hit.caliber,
            excerpt=hit.excerpt,
        ))
    return out


def text_quality_warnings(text: str) -> list[str]:
    """抽取前的基本质量检查，避免把导航页当正文。"""
    warns = []
    if len(text) < 800:
        warns.append(f"正文过短（{len(text)} 字符），可能不是有效内容页")
    if text.count("首页") > 3 and len(text) < 2000:
        warns.append("疑似导航页")
    if "404" in text[:200] or "Not Found" in text[:200]:
        warns.append("页面疑似 404")
    return warns
