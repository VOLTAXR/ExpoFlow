# -*- coding: utf-8 -*-
"""数据源注册表：真实官方入口。

所有 URL 必须经过实际访问验证后登记（verified_at 记录验证日期）。
禁止登记未验证或猜测的链接。
"""
from __future__ import annotations

from dataclasses import dataclass, asdict

from . import paths as core


@dataclass
class Source:
    id: str
    name: str
    url: str
    kind: str            # official / enterprise / media / ugc
    category: str        # 对应 data_class
    region: str
    covers: list[str]    # 可提供的指标 key
    verified_at: str
    note: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------- 国家级

NATIONAL: list[Source] = [
    Source(
        id="stats-gov-national",
        name="国家统计局",
        url="https://www.stats.gov.cn/",
        kind="official", category="official_statistics", region="全国",
        covers=["national_gdp", "national_population", "cpi"],
        verified_at="2026-12-04",
        note="首页可访问；数据栏目 https://www.stats.gov.cn/sj/",
    ),
    Source(
        id="stats-gov-data",
        name="国家统计局-数据查询",
        url="https://data.stats.gov.cn/",
        kind="official", category="official_statistics", region="全国",
        covers=["national_gdp", "population", "income", "consumption"],
        verified_at="2026-12-04",
        note="国家数据平台，可按地区/指标查询",
    ),
]

# ---------------------------------------------------------------- 苏州市

SUZHOU: list[Source] = [
    Source(
        id="suzhou-tjj",
        name="苏州市统计局",
        url="https://tjj.suzhou.gov.cn/",
        kind="official", category="official_statistics", region="苏州市",
        covers=["gdp", "population", "income", "consumption", "industry"],
        verified_at="2026-12-04",
        note="首页实测可访问",
    ),
    Source(
        id="suzhou-tjj-data",
        name="苏州市统计局-统计数据",
        url="https://tjj.suzhou.gov.cn/sztjj/tjsj/tjsj.shtml",
        kind="official", category="official_statistics", region="苏州市",
        covers=["gdp", "population", "income", "consumption", "tourism"],
        verified_at="2026-12-04",
        note="统计公报/统计年鉴/进度数据入口，实测可用",
    ),
    Source(
        id="suzhou-tjj-gongbao",
        name="苏州市统计局-统计公报列表",
        url="https://tjj.suzhou.gov.cn/sztjj/tjgb/nav_list.shtml",
        kind="official", category="official_statistics", region="苏州市",
        covers=["gdp", "population", "income", "consumption", "tourism"],
        verified_at="2026-12-04",
        note="年度国民经济和社会发展统计公报",
    ),
    Source(
        id="suzhou-tjj-nianjian",
        name="苏州统计年鉴",
        url="https://tjj.suzhou.gov.cn/sztjj/tjnj/2025/2025/zk/indexce.htm",
        kind="official", category="official_statistics", region="苏州市",
        covers=["population", "income", "consumption", "tourism", "retail"],
        verified_at="2026-12-04",
        note="2025 年鉴在线版",
    ),
    Source(
        id="suzhou-tjj-gongbao-2025",
        name="苏州市统计局-2025年国民经济和社会发展统计公报",
        url="https://tjj.suzhou.gov.cn/sztjj/tjgb/202604/3dc4b574cabd4e86b36ec5d3280e927c.shtml",
        kind="official", category="official_statistics", region="苏州市",
        covers=["gdp", "population", "income", "consumption", "tourism", "industry"],
        verified_at="2026-12-04",
        note="正文实测可抽取：GDP 27695.1 亿元、人均 21.3 万元、工业机器人产量增速 20.6%",
    ),
    Source(
        id="suzhou-tjj-gongbao-2024",
        name="苏州市统计局-2024年国民经济和社会发展统计公报",
        url="https://tjj.suzhou.gov.cn/sztjj/tjgb/202504/c77512c90a144784beba4870a6b5cc0d.shtml",
        kind="official", category="official_statistics", region="苏州市",
        covers=["gdp", "population", "income", "consumption", "tourism"],
        verified_at="2026-12-04",
        note="上一年度公报，用于交叉验证与趋势对照",
    ),
    Source(
        id="suzhou-gov",
        name="苏州市人民政府",
        url="https://www.suzhou.gov.cn/",
        kind="official", category="official_statistics", region="苏州市",
        covers=["policy", "tourism"],
        verified_at="2026-12-04",
    ),
    Source(
        id="suzhou-data-open",
        name="苏州市公共数据开放平台",
        url="https://data.suzhou.gov.cn/",
        kind="official", category="official_statistics", region="苏州市",
        covers=["population", "transport", "commerce"],
        verified_at="2026-12-04",
        note="SPA 站点，链接需 JS 渲染后获取",
    ),
    Source(
        id="suzhou-swj",
        name="苏州市商务局",
        url="https://www.suzhou.gov.cn/szsrmzf/swj/",
        kind="official", category="official_statistics", region="苏州市",
        covers=["retail", "commerce"],
        verified_at="2026-12-04",
    ),
]

# ---------------------------------------------------------------- 机器人行业

ROBOT_INDUSTRY: list[Source] = [
    Source(
        id="cria",
        name="中国机器人产业联盟",
        url="http://www.cria.org.cn/",
        kind="official", category="third_party_research", region="全国",
        covers=["robot_industry", "robot_market"],
        verified_at="2026-12-04",
    ),
    Source(
        id="worldrobotconf",
        name="世界机器人大会",
        url="https://www.worldrobotconference.com/",
        kind="official", category="enterprise_disclosure", region="全国",
        covers=["robot_expo_case", "robot_pricing"],
        verified_at="2026-12-04",
    ),
]

REGISTRY: dict[str, list[Source]] = {
    "national": NATIONAL,
    "suzhou": SUZHOU,
    "robot": ROBOT_INDUSTRY,
}


def all_sources() -> list[Source]:
    out: list[Source] = []
    for lst in REGISTRY.values():
        out.extend(lst)
    return out


def get(source_id: str) -> Source:
    for s in all_sources():
        if s.id == source_id:
            return s
    raise KeyError(f"未登记数据源：{source_id}")


def by_region(region: str) -> list[Source]:
    key = core.normalize_text(region)
    return [s for s in all_sources() if key in core.normalize_text(s.region) or core.normalize_text(s.region) in key]


def for_metrics(metric_keys: list[str]) -> list[Source]:
    need = set(metric_keys)
    return [s for s in all_sources() if need & set(s.covers)]


def dump() -> list[dict]:
    return [s.to_dict() for s in all_sources()]
