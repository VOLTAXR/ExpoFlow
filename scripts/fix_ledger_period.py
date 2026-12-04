# -*- coding: utf-8 -*-
"""把已有台账里的统计周期从不正确的抓取年份修正为报告期年份。

安全约束：
- 只修正 period 字段，不动 value / source_url / category 等任何其它字段。
- 修正依据是台账里已保存的原始页面文本（01-原始数据/*.txt），
  用与 extract.py 相同的 _year_of 规则重新判定。
- 找不到原始文本或判定失败的条目保持原值，并在输出中列出。
- 默认 dry-run，加 --apply 才写盘。
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core"))

from expoflow import extract as X  # noqa: E402
from expoflow import paths as P  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="修正台账 period")
    ap.add_argument("project_id")
    ap.add_argument("--apply", action="store_true", help="真正写盘（默认只预览）")
    args = ap.parse_args(argv)

    pdir = P.project_dir(args.project_id)
    ledger_path = pdir / "sources.json"
    raw_dir = pdir / "01-原始数据"
    data = json.loads(ledger_path.read_text(encoding="utf-8"))
    rows = data.get("data", []) if isinstance(data, dict) else data

    # 每个数据源对应的原始文本 → 报告期年份
    period_by_stem: dict[str, str | None] = {}
    for txt in sorted(raw_dir.glob("*.txt")):
        text = txt.read_text(encoding="utf-8", errors="replace")
        period_by_stem[txt.stem] = X._period(text)

    # collect_log: source_id → raw_file stem；再拿到该 source 的 url
    log_path = raw_dir / "collect_log.json"
    stem_by_url: dict[str, str] = {}
    if log_path.exists():
        log = json.loads(log_path.read_text(encoding="utf-8"))
        for item in log.get("results", []):
            rel = item.get("raw_file") or ""
            stem = Path(rel).stem if rel else ""
            for u in (item.get("url"), item.get("final_url")):
                if u and stem:
                    stem_by_url[u] = stem

    changed, unchanged, unknown = [], [], []
    for row in rows:
        old = row.get("period")
        url = row.get("source_url") or ""
        stem = stem_by_url.get(url)
        best = period_by_stem.get(stem) if stem else None
        if best and best != old:
            changed.append({"data_id": row.get("data_id"), "metric": row.get("metric"),
                            "old": old, "new": best, "stem": stem})
            row["period"] = best
        elif best:
            unchanged.append(row.get("data_id"))
        else:
            unknown.append({"data_id": row.get("data_id"), "metric": row.get("metric"),
                            "old": old, "url": url[:70]})

    print(f"project: {args.project_id}")
    print(f"raw texts: {len(period_by_stem)}  url->stem 映射: {len(stem_by_url)}")
    print(f"rows: {len(rows)}  changed: {len(changed)}  unchanged: {len(unchanged)}  unresolved: {len(unknown)}")
    for c in changed[:10]:
        print(f"  {c['data_id']} {c['metric']}: {c['old']} -> {c['new']}")
    for u in unknown[:5]:
        print(f"  ? {u['data_id']} {u['metric']} keeps {u['old']}")

    if args.apply and changed:
        backup = ledger_path.with_suffix(".json.bak")
        shutil.copyfile(ledger_path, backup)
        if isinstance(data, dict):
            data["data"] = rows
            payload = data
        else:
            payload = rows
        ledger_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                               encoding="utf-8")
        print(f"applied. backup: {backup}")
    elif changed:
        print("dry-run：加 --apply 才会写盘")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
