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
    level: str = "city"  # city / province / national —— 回退链用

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


# ---------------------------------------------------------------- v0.2.0 四城
# 所有 URL 均经实际访问验证（2026-12-04），正文可抽取关键指标。

BEIJING: list[Source] = [
    Source(
        id="beijing-tjj",
        name="北京市统计局",
        url="https://tjj.beijing.gov.cn/",
        kind="official", category="official_statistics", region="北京市",
        covers=["gdp", "population", "income", "consumption", "industry"],
        verified_at="2026-12-04",
        note="首页实测可访问",
    ),
    Source(
        id="beijing-tjj-gongbao-2025",
        name="北京市统计局-2025年国民经济和社会发展统计公报",
        url="https://tjj.beijing.gov.cn/tjsj_31433/tjgb_31445/ndgb_31446/202603/t20260326_4566469.html",
        kind="official", category="official_statistics", region="北京市",
        covers=["gdp", "population", "income", "consumption", "industry", "tourism"],
        verified_at="2026-12-04",
        note="正文实测可抽取：GDP 52073.4 亿元、人均 23.9 万元、常住人口 2180.0 万人；"
             "该版未披露住宿餐饮业增加值与全市旅游总量",
    ),
]

SHANGHAI: list[Source] = [
    Source(
        id="shanghai-tjj",
        name="上海市统计局",
        url="https://tjj.sh.gov.cn/",
        kind="official", category="official_statistics", region="上海市",
        covers=["gdp", "population", "income", "consumption", "tourism"],
        verified_at="2026-12-04",
        note="首页实测可访问",
    ),
    Source(
        id="shanghai-tjj-gongbao-2025",
        name="上海市统计局-2025年国民经济和社会发展统计公报",
        url="https://tjj.sh.gov.cn/tjgb/20260330/e0772941e8e041eaaad2df850b44ef98.html",
        kind="official", category="official_statistics", region="上海市",
        covers=["gdp", "population", "income", "consumption", "tourism", "exhibition"],
        verified_at="2026-12-04",
        note="正文实测可抽取：GDP 56708.71 亿元、常住人口 2485.41 万人、社零 16600.93 亿元、"
             "举办展览 978 场；该版未直接披露人均地区生产总值",
    ),
]

GUANGZHOU: list[Source] = [
    Source(
        id="guangzhou-tjj",
        name="广州市统计局",
        url="http://tjj.gz.gov.cn/",
        kind="official", category="official_statistics", region="广州市",
        covers=["gdp", "population", "income", "consumption", "industry"],
        verified_at="2026-12-04",
        note="首页实测可访问（http 站点）",
    ),
    Source(
        id="guangzhou-tjj-gongbao-2025",
        name="广州市统计局-2025年国民经济和社会发展统计公报",
        url="http://tjj.gz.gov.cn/stats_newtjyw/tjsj/tjgb/qstjgb/content/post_10800227.html",
        kind="official", category="official_statistics", region="广州市",
        covers=["gdp", "population", "income", "consumption", "industry", "tourism"],
        verified_at="2026-12-04",
        note="正文实测可抽取：GDP 32039.46 亿元（初步核算数）、人均 168279 元、"
             "住宿餐饮业零售额 1229.04 亿元",
    ),
]

SHENZHEN: list[Source] = [
    Source(
        id="shenzhen-tjj",
        name="深圳市统计局",
        url="https://tjj.sz.gov.cn/",
        kind="official", category="official_statistics", region="深圳市",
        covers=["gdp", "population", "income", "consumption", "industry"],
        verified_at="2026-12-04",
        note="首页实测可访问",
    ),
    Source(
        id="shenzhen-tjj-gongbao-2025",
        name="深圳市统计局-2025年国民经济和社会发展统计公报",
        url="https://tjj.sz.gov.cn/zwgk/zfxxgkml/tjsj/tjgb/content/post_12803919.html",
        kind="official", category="official_statistics", region="深圳市",
        covers=["gdp", "population", "income", "consumption", "industry", "tourism"],
        verified_at="2026-12-04",
        note="正文实测可抽取：GDP 38731.80 亿元、人均 213763 元、住宿餐饮业增加值 537.23 亿元",
    ),
]

# 省级兜底：广州/深圳属广东省；北京/上海为直辖市，省级即市级，无需另设。
GUANGDONG: list[Source] = [
    Source(
        id="guangdong-tjj",
        name="广东省统计局",
        url="https://stats.gd.gov.cn/",
        kind="official", category="official_statistics", region="广东省",
        covers=["gdp", "population", "income", "consumption"],
        verified_at="2026-12-04",
        note="省级兜底数据源。实测：首页可访问；公报栏目条文页正文由 JS/附件承载，"
             "直接抓取只得到导航文本，暂无稳定可解析指标。"
             "因此省级回退通常取不到数值，缺失会如实写入 missing.json，不做推测填充。",
        level="province",
    ),
]

# ---------------------------------------------------------------- v0.3.0 三城
# 杭州/武汉直连即可拿到公报正文；成都对直连返回 HTTP 412，需走升级链（渲染/附件）。

HANGZHOU: list[Source] = [
    Source(
        id="hangzhou-tjj",
        name="杭州市统计局",
        url="https://tjj.hangzhou.gov.cn/",
        kind="official", category="official_statistics", region="杭州市",
        covers=["gdp", "population", "income", "consumption", "industry"],
        verified_at="2026-12-04",
        note="首页实测可访问",
    ),
    Source(
        id="hangzhou-tjj-gongbao-2025",
        name="杭州市统计局-2025年国民经济和社会发展统计公报",
        url="https://tjj.hangzhou.gov.cn/col/col1229279682/art/2026/art_99cf56b3747b44b492375d4b4d4943d3.html",
        kind="official", category="official_statistics", region="杭州市",
        covers=["gdp", "population", "income", "consumption", "industry"],
        verified_at="2026-12-04",
        note="直连可抽取：GDP 23011.00 亿元、常住人口 1270.00 万人、社零 9499.00 亿元、"
             "居民收入 80017 元、住宿餐饮业增加值",
    ),
]

CHENGDU: list[Source] = [
    Source(
        id="chengdu-tjj",
        name="成都市统计局",
        url="https://cdstats.chengdu.gov.cn/",
        kind="official", category="official_statistics", region="成都市",
        covers=["gdp", "population", "income", "consumption", "industry"],
        verified_at="2026-12-04",
        note="直连返回 HTTP 412（反爬），需经 Ego Lite 渲染或附件路径访问",
    ),
    Source(
        id="chengdu-tjj-gongbao-2025",
        name="成都市统计局-2025年国民经济和社会发展统计公报",
        url="https://cdstats.chengdu.gov.cn/cdstjj/c154795/2026-04/14/content_58dc076a80974f999828b691bfca027f.shtml",
        kind="official", category="official_statistics", region="成都市",
        covers=["gdp", "population", "income", "consumption", "industry"],
        verified_at="2026-12-04",
        note="直连 412；Ego Lite 渲染后正文仍由前端异步注入，当前仅得栏目壳文本，"
             "采集会如实记为失败并给出原因，不写入任何推测数据",
    ),
]

WUHAN: list[Source] = [
    Source(
        id="wuhan-tjj",
        name="武汉市统计局",
        url="https://tjj.wuhan.gov.cn/",
        kind="official", category="official_statistics", region="武汉市",
        covers=["gdp", "population", "income", "consumption", "industry"],
        verified_at="2026-12-04",
        note="首页实测可访问",
    ),
    Source(
        id="wuhan-tjj-gongbao-2025",
        name="武汉市统计局-2025年国民经济和社会发展统计公报",
        url="https://tjj.wuhan.gov.cn/tjfw/tjgb/202604/t20260408_2750693.shtml",
        kind="official", category="official_statistics", region="武汉市",
        covers=["gdp", "population", "income", "consumption", "industry"],
        verified_at="2026-12-04",
        note="直连可抽取：GDP 22147.35 亿元、常住人口 1386.19 万人、社零 9013.96 亿元、"
             "居民收入 62530 元",
    ),
]

# 省级兜底（首页可达；公报正文多由 JS/附件承载，抽取为尽力而为）
ZHEJIANG: list[Source] = [
    Source(
        id="zhejiang-tjj",
        name="浙江省统计局",
        url="https://tjj.zj.gov.cn/",
        kind="official", category="official_statistics", region="浙江省",
        covers=["gdp", "population", "income", "consumption"],
        verified_at="2026-12-04",
        note="省级兜底；首页可访问，公报正文多由 JS/附件承载，抽取为尽力而为",
        level="province",
    ),
]

SICHUAN: list[Source] = [
    Source(
        id="sichuan-tjj",
        name="四川省统计局",
        url="https://tjj.sc.gov.cn/",
        kind="official", category="official_statistics", region="四川省",
        covers=["gdp", "population", "income", "consumption"],
        verified_at="2026-12-04",
        note="省级兜底；首页可访问，公报正文多由 JS/附件承载，抽取为尽力而为",
        level="province",
    ),
]

HUBEI: list[Source] = [
    Source(
        id="hubei-tjj",
        name="湖北省统计局",
        url="https://tjj.hubei.gov.cn/",
        kind="official", category="official_statistics", region="湖北省",
        covers=["gdp", "population", "income", "consumption"],
        verified_at="2026-12-04",
        note="省级兜底；首页可访问，公报正文多由 JS/附件承载，抽取为尽力而为",
        level="province",
    ),
]

CITY_SOURCES: dict[str, list[Source]] = {
    "北京": BEIJING,
    "上海": SHANGHAI,
    "广州": GUANGZHOU,
    "深圳": SHENZHEN,
    "苏州": SUZHOU,
    "杭州": HANGZHOU,
    "成都": CHENGDU,
    "武汉": WUHAN,
}

# 城市 → 省级兜底
PROVINCE_OF: dict[str, list[Source]] = {
    "广州": GUANGDONG,
    "深圳": GUANGDONG,
    "杭州": ZHEJIANG,
    "成都": SICHUAN,
    "武汉": HUBEI,
}

for _key, _lst in (("beijing", BEIJING), ("shanghai", SHANGHAI),
                   ("guangzhou", GUANGZHOU), ("shenzhen", SHENZHEN),
                   ("guangdong", GUANGDONG), ("hangzhou", HANGZHOU),
                   ("chengdu", CHENGDU), ("wuhan", WUHAN),
                   ("zhejiang", ZHEJIANG), ("sichuan", SICHUAN),
                   ("hubei", HUBEI)):
    REGISTRY[_key] = _lst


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


# ---------------------------------------------------------------- 回退链（v0.2.0）

def same_region(a: str, b: str) -> bool:
    """判断两个地区名是否指同一层级（「苏州」与「苏州市」视为同一，「广东省」不同）。"""
    na, nb = core.normalize_text(a), core.normalize_text(b)
    if not na or not nb:
        return False
    return na in nb or nb in na


def city_sources(city: str) -> list[Source]:
    """该城市已登记的本级数据源（不含省级/国家级）。"""
    for key, lst in CITY_SOURCES.items():
        if same_region(key, city):
            return list(lst)
    return by_region(city)


def chain_for_city(city: str) -> list[Source]:
    """按「市级 → 省级 → 国家级」给出采集链。

    顺序即优先级：先取市级明细，缺少时由下游按指标判断是否回退。
    返回的每一项都带 level，下游据此标注来源层级，避免把省级数据当市级事实。
    """
    chain: list[Source] = []
    chain.extend(city_sources(city))
    for key, lst in PROVINCE_OF.items():
        if same_region(key, city):
            chain.extend(lst)
    chain.extend(NATIONAL)
    # 去重（按 id）
    seen, out = set(), []
    for s in chain:
        if s.id in seen:
            continue
        seen.add(s.id)
        out.append(s)
    return out


def fallback_chain_description(city: str) -> list[dict]:
    """给 missing.json / 审核报告用的回退链说明。"""
    return [{"id": s.id, "name": s.name, "region": s.region, "level": s.level}
            for s in chain_for_city(city)]
