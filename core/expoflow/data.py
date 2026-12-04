# -*- coding: utf-8 -*-
"""数据台账：所有采集数据的唯一入口。

硬性规则（对应需求第七、八、十阶段）：
1. 每条数据必须带来源与链接，缺失即拒收。
2. value 缺失必须为 None，禁止自动填 0 或估算值。
3. 去重按 (metric, region, period, 归一化数值) 内容指纹。
4. 旧数据按 freshness 规则标记 stale，不自动当当前数据。
5. 分类与验证状态只能取配置枚举值。
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, asdict, field
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from . import paths as core

CATEGORIES = {c["id"]: c for c in core.conf("data_class", [])}
VERIFY_STATUS = set(core.conf("verify_status", []))
FRESHNESS = core.conf("freshness", {})

CATEGORY_ALIASES = {
    "官方统计": "official_statistics",
    "企业公开披露": "enterprise_disclosure",
    "第三方研究": "third_party_research",
    "用户提供": "user_provided",
    "模型预测": "model_estimate",
    "未验证信息": "unverified",
}

METRIC_FRESHNESS_KEY = {
    "population": "population_months",
    "gdp": "gdp_months",
    "income": "income_months",
    "consumption": "consumption_months",
    "mall_operation": "mall_operation_months",
    "event_case": "event_case_months",
    "robot_product": "robot_product_months",
}


class DataValidationError(ValueError):
    """数据不符合台账契约。"""


def _same_region(a: str | None, b: str | None) -> bool:
    """地区名是否同一层级（「苏州」≈「苏州市」；「广东省」≠「广州市」）。"""
    na, nb = core.normalize_text(a), core.normalize_text(b)
    if not na or not nb:
        return False
    return na in nb or nb in na


@dataclass
class Datum:
    data_id: str
    metric: str
    value: float | int | str | None
    unit: str | None
    region: str
    period: str | None
    source_name: str
    source_url: str
    publish_date: str | None
    collected_at: str
    caliber: str | None
    category: str
    verify_status: str
    cross_check: list[dict] = field(default_factory=list)
    notes: str | None = None
    excerpt: str | None = None
    content_hash: str | None = None
    freshness: str | None = None
    # 内部字段，不落盘到 schema 之外
    metric_key: str | None = None

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("metric_key", None)
        return d


def normalize_category(raw: str) -> str:
    if raw in CATEGORIES:
        return raw
    if raw in CATEGORY_ALIASES:
        return CATEGORY_ALIASES[raw]
    allowed = "、".join(f"{k}({v['label']})" for k, v in CATEGORIES.items())
    raise DataValidationError(f"未知数据分类：{raw}；允许值：{allowed}")


def _parse_date(text: str | None) -> datetime | None:
    if not text:
        return None
    text = str(text).strip()
    for fmt in ("%Y-%m-%d", "%Y-%m", "%Y", "%Y/%m/%d", "%Y/%m", "%Y年%m月%d日", "%Y年%m月", "%Y年"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    m = re.match(r"^(\d{4})", text)
    if m:
        return datetime(int(m.group(1)), 1, 1)
    return None


def classify_freshness(publish_date: str | None, metric_key: str | None = None,
                       collected_at: str | None = None) -> str:
    """按配置月份阈值判断时效。无法判断返回 unknown，绝不默认 fresh。"""
    pub = _parse_date(publish_date)
    if pub is None:
        return "unknown"
    key = METRIC_FRESHNESS_KEY.get(metric_key or "", None)
    months = FRESHNESS.get(key, FRESHNESS.get("default_months", 18)) if key else FRESHNESS.get("default_months", 18)
    ref = _parse_date(collected_at) or datetime.now()
    age_days = (ref - pub).days
    age_months = age_days / 30.44
    if age_months <= months:
        return "fresh"
    if age_months <= months * 1.5:
        return "aging"
    return "stale"


def validate(datum: Datum) -> Datum:
    """契约校验：绝不静默补值。"""
    if not datum.metric or not str(datum.metric).strip():
        raise DataValidationError("metric 不能为空")
    if not datum.region or not str(datum.region).strip():
        raise DataValidationError(f"{datum.metric}: region 不能为空")
    if not datum.source_name or not str(datum.source_name).strip():
        raise DataValidationError(f"{datum.metric}: source_name 不能为空（必须可追溯）")
    url = (datum.source_url or "").strip()
    if not url:
        raise DataValidationError(f"{datum.metric}: source_url 不能为空（必须可追溯）")
    if not re.match(r"^https?://", url):
        raise DataValidationError(f"{datum.metric}: source_url 必须是 http(s) 链接，收到 {url!r}")
    if datum.category not in CATEGORIES:
        raise DataValidationError(f"{datum.metric}: 非法 category {datum.category!r}")
    if datum.verify_status not in VERIFY_STATUS:
        raise DataValidationError(f"{datum.metric}: 非法 verify_status {datum.verify_status!r}")
    if datum.value == "":
        raise DataValidationError(f"{datum.metric}: value 不允许空字符串，缺失请用 null")
    if datum.collected_at is None:
        raise DataValidationError(f"{datum.metric}: collected_at 不能为空")
    return datum


class Ledger:
    """单项目台账。"""

    def __init__(self, project_id: str):
        self.project_id = project_id
        self.dir = core.project_dir(project_id)
        self.path = self.dir / "sources.json"
        self.data: list[dict] = []
        self._reload()

    def _reload(self) -> None:
        raw = core.read_json(self.path, default=None)
        if raw is None:
            self.data = []
            self.save()          # 新项目立即落盘空台账，保证 sources.json 始终存在
        elif isinstance(raw, dict):
            self.data = raw.get("data", [])
        elif isinstance(raw, list):
            self.data = raw
        else:
            raise ValueError(f"sources.json 结构异常：{type(raw)}")

    # -------------------------------------------------- 编号

    def _next_id(self) -> str:
        nums = []
        for row in self.data:
            m = re.match(r"^D(\d{6})$", str(row.get("data_id", "")))
            if m:
                nums.append(int(m.group(1)))
        return f"D{(max(nums) + 1) if nums else 1:06d}"

    # -------------------------------------------------- 去重

    def find_duplicate(self, datum: Datum) -> dict | None:
        h = core.content_hash(datum.metric, datum.region, datum.period, datum.value, datum.unit)
        for row in self.data:
            if row.get("content_hash") == h:
                return row
            if (row.get("metric") == datum.metric
                    and row.get("region") == datum.region
                    and row.get("period") == datum.period
                    and str(row.get("value")) == str(datum.value)
                    and row.get("unit") == datum.unit):
                return row
        return None

    # -------------------------------------------------- 写入

    def add(self, datum: Datum, allow_duplicate: bool = False) -> tuple[dict, bool]:
        """返回 (落盘记录, 是否新增)。重复时返回既有记录。"""
        validate(datum)
        datum.data_id = datum.data_id or self._next_id()
        datum.content_hash = datum.content_hash or core.content_hash(
            datum.metric, datum.region, datum.period, datum.value, datum.unit
        )
        datum.freshness = datum.freshness or classify_freshness(
            datum.publish_date, datum.metric_key, datum.collected_at
        )
        dup = self.find_duplicate(datum)
        if dup and not allow_duplicate:
            return dup, False
        row = datum.to_dict()
        self.data.append(row)
        self.save()
        return row, True

    def add_many(self, items: Iterable[Datum], allow_duplicate: bool = False) -> dict:
        added, dup, failed = [], [], []
        for item in items:
            try:
                row, is_new = self.add(item, allow_duplicate=allow_duplicate)
                (added if is_new else dup).append(row.get("data_id"))
            except DataValidationError as exc:
                failed.append({"metric": getattr(item, "metric", None), "error": str(exc)})
        return {"added": added, "duplicates": dup, "failed": failed}

    def save(self) -> None:
        payload = {
            "schema": "ai-expo.sources/1.0",
            "project_id": self.project_id,
            "updated_at": core.now_iso(),
            "count": len(self.data),
            "data": self.data,
        }
        core.write_json(self.path, payload)

    # -------------------------------------------------- 查询

    def all(self) -> list[dict]:
        return list(self.data)

    def by_metric(self, metric: str, region: str | None = None) -> list[dict]:
        key = core.normalize_text(metric)
        rows = [r for r in self.data if key in core.normalize_text(r.get("metric"))]
        if region is not None:
            rows = [r for r in rows if _same_region(r.get("region"), region)]
        return rows

    def by_region(self, region: str) -> list[dict]:
        return [r for r in self.data if _same_region(r.get("region"), region)]

    def missing(self, expected: Iterable[str], region: str | None = None) -> list[str]:
        """返回缺失的指标名（value 为 null 也算缺失）。

        region 给定时只按该地区判定，避免"省级有数"掩盖"市级缺数"。
        """
        out = []
        for name in expected:
            rows = self.by_metric(name, region=region)
            if not rows or all(r.get("value") is None for r in rows):
                out.append(name)
        return out

    def fallback_for(self, metric: str, city: str) -> list[dict]:
        """找出该指标在非本级（省/国家）的可用数据，供 missing.json 说明回退。"""
        rows = self.by_metric(metric)
        return [r for r in rows
                if not _same_region(r.get("region"), city) and r.get("value") is not None]

    def stats(self) -> dict:
        by_cat: dict[str, int] = {}
        by_status: dict[str, int] = {}
        by_fresh: dict[str, int] = {}
        null_values = 0
        for row in self.data:
            by_cat[row.get("category", "?")] = by_cat.get(row.get("category", "?"), 0) + 1
            by_status[row.get("verify_status", "?")] = by_status.get(row.get("verify_status", "?"), 0) + 1
            by_fresh[row.get("freshness") or "unknown"] = by_fresh.get(row.get("freshness") or "unknown", 0) + 1
            if row.get("value") is None:
                null_values += 1
        return {
            "total": len(self.data),
            "null_values": null_values,
            "by_category": by_cat,
            "by_verify_status": by_status,
            "by_freshness": by_fresh,
        }


def mark_cross_verified(ledger: Ledger, data_id: str, other_source: dict) -> dict:
    """把一条数据标记为已交叉验证，并记录第二来源。"""
    for row in ledger.data:
        if row.get("data_id") == data_id:
            row.setdefault("cross_check", []).append(other_source)
            if len(row["cross_check"]) >= 1:
                row["verify_status"] = ("official_confirmed"
                                        if row.get("category") == "official_statistics"
                                        else "cross_verified")
            ledger.save()
            return row
    raise KeyError(f"数据编号不存在：{data_id}")
