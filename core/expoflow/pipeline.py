# -*- coding: utf-8 -*-
"""采集管线：统一检索 -> 文本抽取 -> 台账入库。

与旧版的关键差异：不再直接依赖 Ego Lite，而是通过 research 路由，
因此没有 Ego Lite 时也能用 Agent 原生搜索 / 网页抓取 / 本地资料运行。

流程：
1. collect: 按数据源列表检索，原文落盘到 01-原始数据/，记录每次尝试与降级原因
2. extract: 从原文抽取定量指标
3. ingest:  写入 sources.json，自动去重、标分类、判时效
4. 缺失指标显式记录，不自动填充
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import data as E
from . import extract as X
from . import paths as P
from . import research as R
from . import collect_strategy as CS
from . import sources as SRC


@dataclass
class CollectTask:
    id: str
    url: str
    extract: str
    source_id: str
    label: str


def raw_dir(project_id: str) -> Path:
    return P.project_dir(project_id) / "01-原始数据"


def collect(project_id: str, sources: list[SRC.Source],
            mode: str | None = None,
            preferred: list[str] | None = None,
            timeout_ms: int = 45000,
            agent_fetch=None) -> dict:
    """检索并保存原文。

    agent_fetch: 可选回调 (url, extract) -> FetchResult，
                 由 Agent 适配层注入其原生搜索能力。
    """
    rdir = raw_dir(project_id)
    rdir.mkdir(parents=True, exist_ok=True)
    results: list[dict] = []

    # 离线模式只读本地资料，不需要也不允许走动态渲染/附件下载
    runtime_mode = mode or R.assess_mode()
    use_escalation = runtime_mode != "offline"

    for s in sources:
        if use_escalation:
            esc = CS.fetch_with_escalation(
                s.url, timeout_ms=timeout_ms,
                allow_ego=True, allow_attachment=True,
            )
            text = esc.text if esc.ok else ""
            entry = {
                "source_id": s.id,
                "name": s.name,
                "url": s.url,
                "ok": bool(esc.ok),
                "backend": esc.backend or "escalation",
                "final_url": esc.final_url or s.url,
                "chars": len(text),
                "elapsed_ms": 0,
                "error": None if esc.ok else esc.error,
                "attempts": [a.__dict__ for a in esc.attempts],
                "attachment_url": esc.attachment_url or None,
                "metrics_found": sorted(esc.metrics),
                "collected_at": P.now_iso(),
            }
            res_text = text
        else:
            res = R.fetch(
                s.url, extract="text", mode=mode, preferred=preferred,
                timeout_ms=timeout_ms, extra_backend=agent_fetch,
            )
            res_text = res.text
            entry = {
                "source_id": s.id,
                "name": s.name,
                "url": s.url,
                "ok": bool(res.ok),
                "backend": res.backend,
                "final_url": res.final_url,
                "chars": res.chars,
                "elapsed_ms": res.elapsed_ms,
                "error": res.error,
                "attempts": res.attempts,
                "collected_at": P.now_iso(),
            }

        if entry["ok"] and res_text:
            safe = s.id.replace("/", "_")
            (rdir / f"{safe}.txt").write_text(res_text, encoding="utf-8", newline="\n")
            entry["raw_file"] = f"01-原始数据/{safe}.txt"
        results.append(entry)
        P.log_event(project_id, "collect", "info" if entry["ok"] else "warn",
                    f"检索 {s.name}", backend=entry["backend"],
                    ok=entry["ok"], chars=entry["chars"])

    payload = {
        "collected_at": P.now_iso(),
        "mode": mode or R.assess_mode(),
        "attempted": len(sources),
        "succeeded": sum(1 for r in results if r["ok"]),
        "backends_used": sorted({r["backend"] for r in results if r["ok"]}),
        "results": results,
    }
    P.write_json(rdir / "collect_log.json", payload)
    return payload


def collect_urls(project_id: str, urls: list[str], *, prefix: str = "manual",
                 mode: str | None = None, preferred: list[str] | None = None,
                 timeout_ms: int = 45000, agent_fetch=None) -> dict:
    """按 URL 列表检索（用于竞品/案例等临时调研）。"""
    rdir = raw_dir(project_id)
    rdir.mkdir(parents=True, exist_ok=True)
    results = []
    for i, url in enumerate(urls, start=1):
        res = R.fetch(url, extract="text", mode=mode, preferred=preferred,
                      timeout_ms=timeout_ms, extra_backend=agent_fetch)
        entry = {"index": i, "url": url, "ok": res.ok, "backend": res.backend,
                 "chars": res.chars, "error": res.error,
                 "final_url": res.final_url, "collected_at": P.now_iso()}
        if res.ok and res.text:
            fn = f"{prefix}-{i:03d}.txt"
            (rdir / fn).write_text(res.text, encoding="utf-8", newline="\n")
            entry["raw_file"] = f"01-原始数据/{fn}"
        results.append(entry)
    return {"attempted": len(urls),
            "succeeded": sum(1 for r in results if r["ok"]),
            "results": results}


def extract_and_ingest(project_id: str, city: str, ledger: E.Ledger,
                       only_sources: list[str] | None = None,
                       category: str = "official_statistics") -> dict:
    """从已采集原文抽取指标并入库。

    关键：**region 取数据源自身的地区**，不再一律写成项目城市。
    否则省级/国家级回退数据会被当成市级事实（v0.2.0 修复）。
    """
    rdir = raw_dir(project_id)
    log = P.read_json(rdir / "collect_log.json", default={}) or {}
    extracted_rows: list[dict] = []

    for entry in log.get("results", []):
        if not entry.get("ok"):
            continue
        if only_sources and entry["source_id"] not in only_sources:
            continue
        rel = entry.get("raw_file")
        if not rel:
            continue
        path = P.project_dir(project_id) / rel
        if not path.exists():
            continue

        # 数据源地区与层级：决定这条数据算市级还是回退数据
        try:
            src = SRC.get(entry["source_id"])
            region = src.region
            level = src.level
        except KeyError:
            region, level = city, "city"

        text = path.read_text(encoding="utf-8")
        warns = X.text_quality_warnings(text)
        for item in X.extract_city_metrics(text):
            notes = None
            metric_label = item.metric
            if level != "city" and not SRC.same_region(region, city):
                # 回退数据：指标名带上地区前缀，避免与市级同名指标混淆
                metric_label = f"{region}{item.metric}"
                notes = (f"{level} 级回退数据：{region}口径，"
                         f"非{city}市级披露值，不得作为市级事实引用")
            datum = E.Datum(
                data_id="", metric=metric_label, value=item.value, unit=item.unit,
                region=region, period=item.period,
                source_name=entry["name"],
                source_url=entry.get("final_url") or entry["url"],
                publish_date=None, collected_at=P.today(),
                caliber=item.caliber, category=category,
                verify_status="single_source",
                excerpt=item.excerpt, metric_key=item.metric_key,
                notes=notes,
            )
            try:
                row, is_new = ledger.add(datum)
                extracted_rows.append({"metric": metric_label, "value": item.value,
                                       "is_new": is_new, "data_id": row.get("data_id"),
                                       "region": region, "level": level,
                                       "source": entry["name"]})
            except E.DataValidationError as exc:
                extracted_rows.append({"metric": metric_label, "error": str(exc)})
        if warns:
            P.log_event(project_id, "extract", "warn",
                        f"{entry['name']} 质量问题", warnings=warns)

    return {"extracted": extracted_rows, "count": len(extracted_rows)}


def ingest_documents(project_id: str, city: str, ledger: E.Ledger,
                     documents: list[dict], category: str = "user_provided") -> dict:
    """把用户提供的本地资料登记进台账。

    documents: [{"path": 绝对路径, "name": 显示名, "period": 统计周期,
                 "metric": 指标名, "value": 数值, "unit": 单位,
                 "caliber": 口径, "publish_date": 发布日期}]
    离线模式下这些是唯一数据来源，分类固定为 user_provided。
    """
    added = []
    for doc in documents:
        datum = E.Datum(
            data_id="",
            metric=doc.get("metric") or doc["name"],
            value=doc.get("value"),
            unit=doc.get("unit"),
            region=doc.get("region") or city,
            period=doc.get("period"),
            source_name=doc.get("source_name") or f"用户提供：{doc['name']}",
            source_url=doc.get("source_url") or f"file://{doc['path']}",
            publish_date=doc.get("publish_date"),
            collected_at=P.today(),
            caliber=doc.get("caliber"),
            category=category,
            verify_status="unverified",
            notes=doc.get("notes") or "用户提供资料，未经交叉验证",
            excerpt=doc.get("excerpt"),
        )
        try:
            row, is_new = ledger.add(datum)
            added.append({"data_id": row.get("data_id"), "is_new": is_new,
                          "metric": datum.metric})
        except E.DataValidationError as exc:
            added.append({"metric": datum.metric, "error": str(exc)})
    return {"count": len(added), "items": added}


def compute_missing(project_id: str, expected: list[str],
                    city: str | None = None) -> dict:
    """计算缺失指标，并记录可用的省/国家级回退。

    - 缺失判定只看**本级（市级）**数据：省级有数不代表市级披露。
    - 若省/国家级存在同名指标，写进 fallback，供报告标注"回退参考"。
    """
    ledger = E.Ledger(project_id)
    if city is None:
        proj = P.read_json(P.project_dir(project_id) / "project.json", default={}) or {}
        city = proj.get("city") or ""
    missing = ledger.missing(expected, region=city if city else None)

    fallback = []
    for name in missing:
        rows = ledger.fallback_for(name, city) if city else []
        if not rows:
            continue
        for r in rows:
            fallback.append({
                "metric": name,
                "fallback_region": r.get("region"),
                "fallback_value": r.get("value"),
                "fallback_unit": r.get("unit"),
                "source_name": r.get("source_name"),
                "source_url": r.get("source_url"),
                "note": "市级未披露，此为上级地区口径，仅作参考，不得当作市级事实",
            })

    payload = {
        "generated_at": P.now_iso(),
        "city": city,
        "expected": expected,
        "missing": missing,
        "fallback": fallback,
        "note": ("缺失指标不做自动填充。请补采或由用户提供；"
                 "缺失数据不得进入正式测算结论。"
                 "fallback 为上级地区同指标，仅供对照，已按地区隔离存储。"),
    }
    P.write_json(raw_dir(project_id) / "missing.json", payload)
    return payload


def cross_validate(project_id: str, ledger: E.Ledger, city: str,
                   tolerance_pct: float = 5.0) -> dict:
    from collections import defaultdict
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in ledger.all():
        key = f"{row.get('metric')}|{row.get('period')}|{row.get('unit')}"
        groups[key].append(row)

    report = []
    for key, rows in groups.items():
        if len(rows) < 2:
            continue
        nums = [(r.get("data_id"), r.get("value"), r.get("source_name"))
                for r in rows if isinstance(r.get("value"), (int, float))]
        if len(nums) < 2:
            continue
        vals = [n[1] for n in nums]
        lo, hi = min(vals), max(vals)
        mid = sum(vals) / len(vals)
        spread = (hi - lo) / mid * 100 if mid else 0
        status = "conflicted" if spread > tolerance_pct else "cross_verified"
        report.append({"key": key, "values": nums, "spread_pct": round(spread, 2),
                       "status": status,
                       "action": "人工复核" if status == "conflicted" else "可直接引用"})
        for r in rows:
            if r.get("value") is not None:
                r["verify_status"] = status if status == "conflicted" else (
                    "official_confirmed"
                    if r.get("category") == "official_statistics" and len(rows) >= 2
                    else "cross_verified")
    ledger.save()

    out = {
        "generated_at": P.now_iso(),
        "tolerance_pct": tolerance_pct,
        "checked_groups": len(report),
        "report": report,
        "note": "跨来源差异超过阈值时不取平均值，标记 conflicted 交人工判定。",
    }
    target = P.project_dir(project_id) / "02-市场调研"
    target.mkdir(parents=True, exist_ok=True)
    P.write_json(target / "cross_validate.json", out)
    return out
