# -*- coding: utf-8 -*-
"""统计公报通用解析器单元测试（v0.2.0）。

覆盖三类断言：
1. 结构：章节切分、标题归一化
2. 容错：脚注标记、括注、系词、单位换算、限定语排除
3. 真实夹具：北京/上海/广州/深圳/苏州 五份公报的抽取结果与原文一致

夹具来自真实公报正文（见 tests/fixtures/bulletins/MANIFEST.json），
不联网也能回归。
"""
from __future__ import annotations

import json
from pathlib import Path

import _bootstrap  # noqa: F401  统一 ROOT 与编码
from expoflow import bulletin as B

ROOT = _bootstrap.ROOT
FIXTURES = ROOT / "tests" / "fixtures" / "bulletins"

RESULTS: list[dict] = []


def record(cid: str, name: str, ok: bool, detail: str) -> None:
    RESULTS.append({"id": cid, "name": name, "status": "pass" if ok else "fail",
                    "detail": detail})
    print(f"[{'PASS' if ok else 'FAIL'}] {cid} {name}")
    print(f"       {detail}")


def fixture(city: str) -> str:
    return (FIXTURES / f"{city}-2025.txt").read_text(encoding="utf-8")


# ---------------------------------------------------------------- B01 章节切分

def b01_sections() -> None:
    """标题与正文连排时也要能切出章节（北京/广州公报就是这样）。"""
    text = ("回首过去，成效显著。一、综合初步核算，全年实现地区生产总值100.5亿元。"
            "二、农业全年粮食产量20万吨。十一、人口、人民生活和社会保障年末常住人口500万人。")
    secs = B.split_sections(text)
    titles = [s.title for s in secs]
    ok = (len(secs) == 3
          and B.split_sections(fixture("北京")) is not None
          and all(t.strip() for t in titles))
    # 真实夹具：北京应切出 12+ 个章节，且第一章含「综合」
    bj = B.split_sections(fixture("北京"))
    ok = ok and len(bj) >= 10 and any("综合" in s.title for s in bj)
    record("B01", "按中文数字标题切分章节", ok,
           f"合成用例 {len(secs)} 段；北京公报 {len(bj)} 段，首段={bj[0].heading[:20]}")


# ---------------------------------------------------------------- B02 容错抽取

def b02_annotation_tolerance() -> None:
    """指标名与数值之间允许脚注、括注、系词。"""
    cases = [
        ("年末全市常住人口[4]2180.0万人", "population", 2180.0),
        ("全市人均地区生产总值为23.9万元", "per_capita_gdp", 23.9),
        ("实现地区生产总值（初步核算数）32039.46亿元", "gdp", 32039.46),
        ("实现地区生产总值27695.1亿元", "gdp", 27695.1),
    ]
    bad = []
    for text, key, expect in cases:
        hit = B.extract_metric(text, B.metric_spec(key))
        got = hit.value if hit else None
        if got is None or abs(got - expect) > 1e-6:
            bad.append(f"{text[:26]} -> {got}（期望 {expect}）")
    record("B02", "脚注/括注/系词容错", not bad,
           f"{len(cases)} 个用例，失败 {len(bad)}" + (f"：{bad}" if bad else ""))


# ---------------------------------------------------------------- B03 单位换算

def b03_unit_conversion() -> None:
    """元→万元、万亿→亿 必须换算正确。"""
    per = B.extract_metric("人均地区生产总值168279元", B.metric_spec("per_capita_gdp"))
    wan = B.extract_metric("人均地区生产总值21.3万元", B.metric_spec("per_capita_gdp"))
    wanyi = B.extract_metric("地区生产总值4.5万亿元", B.metric_spec("gdp"))
    yi = B.extract_metric("地区生产总值45000亿元", B.metric_spec("gdp"))
    ok = (per is not None and abs(per.value - 16.8279) < 1e-4
          and wan is not None and abs(wan.value - 21.3) < 1e-6
          and wanyi is not None and abs(wanyi.value - 45000.0) < 1e-6
          and yi is not None and abs(yi.value - 45000.0) < 1e-6)
    record("B03", "单位归一（元↔万元、万亿↔亿）", ok,
           f"168279元→{per.value if per else None}万元；4.5万亿→{wanyi.value if wanyi else None}亿元")


# ---------------------------------------------------------------- B04 限定语排除

def b04_exclusion() -> None:
    """「乡村休闲旅游接待游客」不得被当成全市接待游客。"""
    text = ("二、农业全市乡村休闲旅游接待游客2247.8万人次，实现总收入33.3亿元。"
            "十一、文化、旅游、卫生和体育全年接待游客5000.0万人次。")
    hit = B.extract_metric(text, B.metric_spec("tourism_visitors"))
    ok = hit is not None and abs(hit.value - 5000.0) < 1e-6
    record("B04", "限定语排除（乡村休闲旅游）", ok,
           f"命中 {hit.value if hit else None}（应为 5000.0，不能取 2247.8）")


# ---------------------------------------------------------------- B05 缺失不猜

def b05_missing_returns_none() -> None:
    """原文没有的指标必须返回 None，不能编造。"""
    text = "一、综合全年实现地区生产总值100.0亿元。"
    hits = B.parse_metrics(text)
    ok = ("gdp" in hits and "population" not in hits
          and "retail_sales" not in hits)
    record("B05", "缺失指标返回 None 而非编造", ok,
           f"抽到 {sorted(hits)}")


# ---------------------------------------------------------------- B06 真实夹具

EXPECT = {
    "北京": {"gdp": 52073.4, "population": 2180.0, "per_capita_gdp": 23.9,
             "retail_sales": 13677.0, "urban_income": 89090.0},
    "上海": {"gdp": 56708.71, "population": 2485.41,
             "retail_sales": 16600.93, "urban_income": 91987.0},
    "广州": {"gdp": 32039.46, "population": 1910.10, "per_capita_gdp": 16.8279,
             "retail_sales": 11032.38, "urban_income": 80591.0,
             "hotel_catering_retail": 1229.04},
    "深圳": {"gdp": 38731.80, "population": 1824.85, "per_capita_gdp": 21.3763,
             "retail_sales": 10259.93, "urban_income": 84945.0,
             "hotel_catering_value": 537.23},
    "苏州": {"gdp": 27695.1, "population": 1304.77, "per_capita_gdp": 21.3,
             "retail_sales": 9092.2},
    # v0.3.0 新增
    "杭州": {"gdp": 23011.0, "population": 1270.0, "retail_sales": 9499.0,
             "urban_income": 80017.0},
    "武汉": {"gdp": 22147.35, "population": 1386.19, "retail_sales": 9013.96,
             "urban_income": 62530.0},
}


def b06_real_fixtures() -> None:
    """五份真实公报的抽取结果必须与人工核对值一致。"""
    problems = []
    for city, expect in EXPECT.items():
        if not (FIXTURES / f"{city}-2025.txt").exists():
            problems.append(f"{city}: 缺夹具")
            continue
        hits = B.parse_metrics(fixture(city))
        for key, want in expect.items():
            hit = hits.get(key)
            got = hit.value if hit else None
            if got is None:
                problems.append(f"{city}.{key} 未抽到（期望 {want}）")
            elif abs(got - want) > max(0.01, abs(want) * 1e-6):
                problems.append(f"{city}.{key}={got} ≠ {want}")
    record("B06", "真实公报夹具抽取正确", not problems,
           f"{len(EXPECT)} 城，问题 {len(problems)}" + (f"：{problems[:4]}" if problems else ""))


# ---------------------------------------------------------------- B07 夹具完整性

def b07_manifest() -> None:
    """夹具必须带来源清单（URL/时间/摘要），保证可追溯。"""
    path = FIXTURES / "MANIFEST.json"
    if not path.exists():
        record("B07", "夹具来源清单完整", False, "缺 MANIFEST.json")
        return
    man = json.loads(path.read_text(encoding="utf-8"))
    bad = [c for c, v in man.items()
           if not v.get("source_url", "").startswith(("http://", "https://"))
           or not v.get("sha256") or not v.get("captured_at")]
    record("B07", "夹具来源清单完整", not bad,
           f"{len(man)} 份夹具，缺来源信息 {len(bad)} 份")


CASES = [b01_sections, b02_annotation_tolerance, b03_unit_conversion,
         b04_exclusion, b05_missing_returns_none, b06_real_fixtures, b07_manifest]


def main() -> int:
    print("ExpoFlow 统计公报通用解析器测试")
    print("=" * 70)
    for fn in CASES:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            import traceback
            record(fn.__name__, fn.__name__, False,
                   f"{type(exc).__name__}: {exc}\n{traceback.format_exc()[-400:]}")
    passed = sum(1 for r in RESULTS if r["status"] == "pass")
    failed = len(RESULTS) - passed
    print("=" * 70)
    print(f"通过 {passed} / 失败 {failed}（共 {len(RESULTS)}）")
    out = ROOT / "tests" / "results_bulletin.json"
    out.write_text(json.dumps({"passed": passed, "failed": failed,
                               "results": RESULTS}, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"写入 {out}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())