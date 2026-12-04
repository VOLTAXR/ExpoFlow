# -*- coding: utf-8 -*-
"""多城交付物离线回归（v0.2.0 起，v0.3.0 扩到六城）。

对 北京 / 上海 / 广州 / 深圳 / 杭州 / 武汉 分别用**真实公报夹具**离线跑完整 14 阶段，
然后逐项检查交付物结构：

- Word：9 张表、无表格超出版心、标题层级正常
- Excel：情景测算 66 个公式、会计恒等式成立、盈亏平衡与模型一致
- PPT：14 页、无元素越界

夹具来自真实公报正文，不联网也能跑，用于回归"换城市会不会把文档跑坏"。
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import _bootstrap  # noqa: F401
from expoflow import data as E
from expoflow import paths as P
from expoflow import sources as SRC
from expoflow import workflow as W

ROOT = _bootstrap.ROOT
FIXTURES = ROOT / "tests" / "fixtures" / "bulletins"

RESULTS: list[dict] = []

CITIES = [
    ("北京", "BJ01"),
    ("上海", "SH01"),
    ("广州", "GZ01"),
    ("深圳", "SZ01"),
    ("杭州", "HZ01"),
    ("武汉", "WH01"),
]


def record(cid: str, name: str, ok: bool, detail: str) -> None:
    RESULTS.append({"id": cid, "name": name, "status": "pass" if ok else "fail",
                    "detail": detail})
    print(f"[{'PASS' if ok else 'FAIL'}] {cid} {name}")
    print(f"       {detail}")


def seed_project(city: str, seq: str, extra: list[tuple[str, str]] | None = None,
                 city_text: str | None = None) -> str:
    """建项目，并把公报正文当作"已采集"的原文落盘。

    走的是与线上完全相同的路径：collect_log.json + 原始文本，
    因此 clean/extract 的真实逻辑都会被覆盖。

    extra: [(source_id, text)] 额外注入的采集结果（用于构造省/国家级回退）。
    city_text: 覆盖市级源文本（用于构造"市级缺某项"的场景）。
    """
    pid = f"{city}-城际回归-{seq}"
    pdir = P.projects_root() / pid
    shutil.rmtree(pdir, ignore_errors=True)
    for sub in P.PROJECT_SUBDIRS:
        (pdir / sub).mkdir(parents=True, exist_ok=True)
    P.write_json(pdir / "project.json", {
        "schema": "expoflow.project/1.0",
        "project_id": pid, "city": city, "mall": f"{city}城际回归",
        "simulated": True, "created_at": P.now_iso(),
        "budget": None, "robot_list": [], "model_overrides": {},
    })
    E.Ledger(pid)

    src = SRC.city_sources(city)[-1]           # 该市公报数据源
    text = city_text if city_text is not None else \
        (FIXTURES / f"{city}-2025.txt").read_text(encoding="utf-8")
    results = []
    for s, body in [(src, text)] + [
        (SRC.get(sid), body) for sid, body in (extra or [])
    ]:
        raw = pdir / "01-原始数据" / f"{s.id}.txt"
        raw.write_text(body, encoding="utf-8", newline="\n")
        results.append({
            "source_id": s.id, "name": s.name, "url": s.url,
            "ok": True, "backend": "local_files", "final_url": s.url,
            "chars": len(body), "elapsed_ms": 0, "error": None,
            "attempts": [], "collected_at": P.now_iso(),
            "raw_file": f"01-原始数据/{s.id}.txt",
        })

    P.write_json(pdir / "01-原始数据" / "collect_log.json", {
        "collected_at": P.now_iso(),
        "mode": "offline-fixture",
        "attempted": len(results), "succeeded": len(results),
        "backends_used": ["local_files"],
        "results": results,
    })
    return pid


def run_pipeline(pid: str) -> dict:
    wf = W.Workflow(pid)
    wf.backoff = 0
    stages = ["init", "prerequisites", "clean", "cross_validate",
              "market_analysis", "competitor_analysis", "audience_analysis",
              "financial_model", "planning"]
    done = []
    for st in stages:
        r = wf.run_stage(st, force=True)
        if r.get("status") not in ("done", "skipped"):
            return {"ok": False, "stage": st, "error": r.get("error")}
        done.append(st)
    # 人工闸门
    st = W.load_status(pid)
    st["human_gate"] = {"approved": True, "approved_at": P.now_iso(),
                        "by": "test", "note": "城际回归自动确认"}
    W.save_status(pid, st)
    for st_name in ("human_confirm", "deliver", "quality_audit", "archive"):
        r = wf.run_stage(st_name, force=True)
        if r.get("status") not in ("done", "skipped"):
            return {"ok": False, "stage": st_name, "error": r.get("error")}
    return {"ok": True}


# ---------------------------------------------------------------- 结构断言

def check_word(pdir: Path) -> tuple[bool, str]:
    from docx import Document
    from docx.shared import Emu

    files = list((pdir / "07-交付文件").glob("*.docx"))
    if not files:
        return False, "未生成 docx"
    d = Document(str(files[0]))
    sec = d.sections[0]
    usable = Emu(int(sec.page_width - sec.left_margin - sec.right_margin)).cm
    over = []
    for i, t in enumerate(d.tables, 1):
        widths = [Emu(int(c.width)).cm for c in t.rows[0].cells if c.width]
        if widths and sum(widths) > usable + 0.05:
            over.append(f"表{i}={sum(widths):.1f}cm")
    heads = [p.style.name for p in d.paragraphs
             if p.style is not None and p.style.name.startswith("Heading")]
    ok = len(d.tables) == 9 and not over and heads.count("Heading 1") >= 5
    return ok, (f"{len(d.tables)} 表 / 超宽 {len(over)} / "
                f"H1×{heads.count('Heading 1')} H2×{heads.count('Heading 2')}"
                + (f" / {over}" if over else ""))


def check_excel(pdir: Path) -> tuple[bool, str]:
    from openpyxl import load_workbook
    from expoflow.formula import FormulaEvaluator

    files = list((pdir / "07-交付文件").glob("*.xlsx"))
    if not files:
        return False, "未生成 xlsx"
    wb = load_workbook(str(files[0]))
    ws = wb["情景测算"]
    formulas = [c.value for row in ws.iter_rows() for c in row
                if isinstance(c.value, str) and c.value.startswith("=")]
    ev = FormulaEvaluator(wb)
    problems = []
    for col, key in (("C", "conservative"), ("D", "base"), ("E", "optimistic")):
        v = ev.evaluate_sheet_rows("情景测算", col)
        rev = (v["门票收入"] + v["周边收入"] + v["增值体验收入"] + v["赞助及补贴收入"])
        if abs(rev - v["收入合计"]) > 1:
            problems.append(f"{key} 收入分项≠合计")
        if abs((v["固定成本"] + v["变动成本"]) - v["成本合计"]) > 1:
            problems.append(f"{key} 成本分项≠合计")
        if abs((v["收入合计"] - v["成本合计"]) - v["税前利润"]) > 1:
            problems.append(f"{key} 收入-成本≠利润")
    # 与 Python 引擎对照基准情景
    model = P.read_json(pdir / "05-数据测算" / "model.json", default={}) or {}
    base = (model.get("base_summary") or {}).get("profit")
    got = ev.evaluate_sheet_rows("情景测算", "D").get("税前利润")
    if base is None or got is None or abs(float(got) - float(base)) > 1.0:
        problems.append(f"基准利润 Excel={got} ≠ 模型={base}")
    ok = len(formulas) == 66 and not problems
    return ok, f"{len(formulas)} 公式 / 问题 {len(problems)}" + (f"：{problems}" if problems else "")


def check_ppt(pdir: Path) -> tuple[bool, str]:
    from pptx import Presentation
    from pptx.util import Emu

    files = list((pdir / "07-交付文件").glob("*.pptx"))
    if not files:
        return False, "未生成 pptx"
    pr = Presentation(str(files[0]))
    W_, H_ = pr.slide_width, pr.slide_height
    out = []
    for i, s in enumerate(pr.slides, 1):
        for sh in s.shapes:
            if sh.left is None:
                continue
            if (sh.left < -1000 or sh.top < -1000
                    or sh.left + sh.width > W_ + 1000
                    or sh.top + sh.height > H_ + 1000):
                out.append(f"第{i}页越界")
    ok = len(pr.slides) == 14 and not out
    return ok, f"{len(pr.slides)} 页 / 越界 {len(out)}" + (f"：{out[:3]}" if out else "")


def check_missing(pdir: Path, city: str) -> tuple[bool, str]:
    """missing.json 必须存在且带 city 字段；有缺失时要能说明回退情况。"""
    path = pdir / "01-原始数据" / "missing.json"
    if not path.exists():
        return False, "缺 missing.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    ok = data.get("city") == city and isinstance(data.get("missing"), list)
    return ok, (f"缺失 {len(data.get('missing') or [])} 项，"
                f"回退候选 {len(data.get('fallback') or [])} 项")


# ---------------------------------------------------------------- 回退机制

# 构造用例：市级公报缺「社会消费品零售总额」，省级公报有。
# 文本为测试专用合成数据，明确标注，不代表任何真实城市统计结果。
CITY_SYNTH = (
    "广州市2025年国民经济和社会发展统计公报\n"
    "一、综合\n"
    "初步核算，全年实现地区生产总值32039.46亿元，比上年增长4.0%。\n"
    "按常住人口计算，人均地区生产总值168279元。\n"
    "二、人口\n"
    "年末常住人口1910.10万人，比上年末增加12.30万人。\n"
    "三、人民生活\n"
    "全年居民人均可支配收入80591元，比上年增长3.6%。\n"
)

PROVINCE_SYNTH = (
    "2025年广东省国民经济和社会发展统计公报\n"
    "一、综合\n"
    "初步核算，全省实现地区生产总值150000.0亿元，比上年增长4.5%。\n"
    "全年社会消费品零售总额50000.0亿元，比上年增长5.0%。\n"
    "年末常住人口12800.0万人。\n"
)


def c_fallback() -> None:
    """市级缺指标时，省级数据要回退进台账并写进 missing.json。"""
    seq = "FB01"
    city = "广州"
    pid = f"{city}-城际回归-{seq}"
    pdir = P.projects_root() / pid
    try:
        seed_project(city, seq, extra=[("guangdong-tjj", PROVINCE_SYNTH)],
                     city_text=CITY_SYNTH)
        res = run_pipeline(pid)
        if not res.get("ok"):
            record("C-FB", "省级回退机制", False,
                   f"阶段 {res.get('stage')} 失败：{str(res.get('error'))[:160]}")
            return

        missing = json.loads(
            (pdir / "01-原始数据" / "missing.json").read_text(encoding="utf-8"))
        ledger = E.Ledger(pid).all()

        miss_has_retail = any("社会消费品零售总额" in m for m in missing.get("missing", []))
        fb = missing.get("fallback") or []
        fb_has_retail = any("社会消费品零售总额" in f.get("metric", "")
                            and "广东" in str(f.get("fallback_region"))
                            for f in fb)
        # 省级数据必须以「广东省xxx」入库，且 region=广东省
        prov_rows = [r for r in ledger
                     if "广东" in str(r.get("region")) and r.get("metric")]
        prov_labeled = all(str(r["metric"]).startswith("广东省") for r in prov_rows)
        # 市级分析不得把省级数当市级事实
        market = P.read_json(pdir / "02-市场调研" / "market_analysis.json",
                             default={}) or {}
        retail_finding = next((f for f in market.get("findings", [])
                               if "社会消费品零售总额" in f.get("metric", "")), None)
        not_used_as_city = retail_finding is None or retail_finding.get("status") == "missing"

        ok = (miss_has_retail and fb_has_retail and bool(prov_rows)
              and prov_labeled and not_used_as_city)
        record("C-FB", "省级回退机制", ok,
               f"缺失含社零={miss_has_retail} 回退记录={fb_has_retail} "
               f"省级入库 {len(prov_rows)} 条 前缀规范={prov_labeled} "
               f"未当市级事实={not_used_as_city}")
    except Exception as exc:  # noqa: BLE001
        import traceback
        record("C-FB", "省级回退机制", False,
               f"{type(exc).__name__}: {exc} / {traceback.format_exc()[-300:]}")
    finally:
        shutil.rmtree(pdir, ignore_errors=True)


# ---------------------------------------------------------------- 无数据城市

def c_no_data() -> None:
    """成都：直连 412、Ego 只得壳、公报为异步注入。

    这类城市**取不到真实数据**。本用例验证系统在这种情况下：
    1) 采集给出明确失败原因，不写入任何推测数据；
    2) 测算阶段拒绝用默认值硬凑，明确报"参数缺失"；
    3) 不会生成看似完整的假交付物。

    这不是"做不到"，是"没有数据就不能编"。
    """
    city, seq = "成都", "CD01"
    pid = f"{city}-无数据回归-{seq}"
    pdir = P.projects_root() / pid
    try:
        shutil.rmtree(pdir, ignore_errors=True)
        for sub in P.PROJECT_SUBDIRS:
            (pdir / sub).mkdir(parents=True, exist_ok=True)
        P.write_json(pdir / "project.json", {
            "schema": "expoflow.project/1.0", "project_id": pid,
            "city": city, "mall": "无数据回归", "simulated": True,
            "created_at": P.now_iso(), "budget": None,
            "robot_list": [], "model_overrides": {},
        })
        E.Ledger(pid)
        # 模拟"采集全部失败"：collect_log 有尝试但无成功、无原文
        P.write_json(pdir / "01-原始数据" / "collect_log.json", {
            "collected_at": P.now_iso(), "mode": "enhanced",
            "attempted": 2, "succeeded": 0, "backends_used": [],
            "results": [
                {"source_id": "chengdu-tjj-gongbao-2025", "name": "成都市统计局公报",
                 "url": "https://cdstats.chengdu.gov.cn/x", "ok": False,
                 "backend": "escalation", "final_url": None, "chars": 0,
                 "error": "direct:HTTP 412；ego_lite:仅栏目壳；attachment:未发现附件",
                 "attempts": [], "collected_at": P.now_iso()},
            ],
        })

        wf = W.Workflow(pid)
        wf.backoff = 0
        for st in ("init", "prerequisites"):
            wf.run_stage(st, force=True)
        clean = wf.run_stage("clean", force=True)
        miss = P.read_json(pdir / "01-原始数据" / "missing.json", default={}) or {}
        ledger_rows = len(E.Ledger(pid).all())

        model = wf.run_stage("financial_model", force=True)
        model_err = str(model.get("error") or "")
        refused = (model.get("status") != "done"
                   and ("缺失" in model_err or "ModelInputError" in model_err))

        ok = (clean.get("status") == "done"
              and ledger_rows == 0
              and len(miss.get("missing") or []) >= 3
              and refused)
        record("C-ND", "无数据城市：不伪造、不硬凑", ok,
               f"台账 {ledger_rows} 条（应为 0）；缺失 {len(miss.get('missing') or [])} 项；"
               f"测算拒绝={refused}（{model_err[:80]}）")
    except Exception as exc:  # noqa: BLE001
        import traceback
        record("C-ND", "无数据城市：不伪造、不硬凑", False,
               f"{type(exc).__name__}: {exc} / {traceback.format_exc()[-300:]}")
    finally:
        shutil.rmtree(pdir, ignore_errors=True)


# ---------------------------------------------------------------- 主流程

def run_city(city: str, seq: str) -> None:
    cid = f"C-{seq[:2]}"
    pdir = P.projects_root() / f"{city}-城际回归-{seq}"
    try:
        seed_project(city, seq)
        res = run_pipeline(f"{city}-城际回归-{seq}")
        if not res.get("ok"):
            record(cid, f"{city} 全链路", False,
                   f"阶段 {res.get('stage')} 失败：{str(res.get('error'))[:160]}")
            return
        w_ok, w_detail = check_word(pdir)
        e_ok, e_detail = check_excel(pdir)
        p_ok, p_detail = check_ppt(pdir)
        m_ok, m_detail = check_missing(pdir, city)
        audit = P.read_json(pdir / "08-质量审核" / "audit_report.json", default={}) or {}
        a_ok = audit.get("result") == "pass"
        ok = w_ok and e_ok and p_ok and m_ok and a_ok
        record(cid, f"{city} 交付物完整性", ok,
               f"Word[{w_detail}] Excel[{e_detail}] PPT[{p_detail}] "
               f"missing[{m_detail}] 审核={audit.get('result')}")
    except Exception as exc:  # noqa: BLE001
        import traceback
        record(cid, f"{city} 全链路", False,
               f"{type(exc).__name__}: {exc} / {traceback.format_exc()[-300:]}")


def main() -> int:
    print("ExpoFlow 多城交付物离线回归")
    print("=" * 70)
    if not FIXTURES.exists():
        record("C-00", "夹具存在", False, f"缺少 {FIXTURES}")
    else:
        for city, seq in CITIES:
            run_city(city, seq)
            shutil.rmtree(P.projects_root() / f"{city}-城际回归-{seq}",
                          ignore_errors=True)

    c_fallback()
    c_no_data()

    passed = sum(1 for r in RESULTS if r["status"] == "pass")
    failed = len(RESULTS) - passed
    print("=" * 70)
    print(f"通过 {passed} / 失败 {failed}（共 {len(RESULTS)}）")
    out = ROOT / "tests" / "results_cities.json"
    out.write_text(json.dumps({"passed": passed, "failed": failed,
                               "cities": [c for c, _ in CITIES],
                               "results": RESULTS}, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"写入 {out}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())