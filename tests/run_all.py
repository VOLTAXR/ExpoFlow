# -*- coding: utf-8 -*-
"""全量回归：依次跑所有测试套件，汇总结果。

用法：python tests/run_all.py
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

_BOOT = Path(__file__).resolve().parents[1]
if str(_BOOT) not in sys.path:
    sys.path.insert(0, str(_BOOT))
import _bootstrap  # noqa: E402,F401  统一 ROOT 与编码
ROOT = _bootstrap.ROOT
PY = sys.executable

SUITES = [
    ("核心引擎", "tests/test_core_engine.py"),
    ("检索路由", "tests/test_research_routing.py"),
    ("公式求值", "tests/test_formula.py"),
    ("Schema 校验", "tests/validate_schemas.py"),
    ("Skills 规范", "tests/validate_skills.py"),
    ("项目验收", "tests/run_acceptance.py"),
    ("公报解析器", "tests/test_bulletin_parser.py"),
    ("采集升级策略", "tests/test_collect_upgrade.py"),
    ("多城离线回归", "tests/test_city_matrix.py"),
    ("端到端真实 CLI", "tests/test_e2e_cli.py"),
]


def main() -> int:
    print("=" * 70)
    print("ExpoFlow 全量回归")
    print(f"时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Python：{sys.version.split()[0]}")
    print("=" * 70)

    results = []
    for name, rel in SUITES:
        path = ROOT / rel
        print(f"\n{'─' * 70}\n▶ {name}  ({rel})\n{'─' * 70}")
        if not path.exists():
            print(f"  ✗ 文件不存在：{path}")
            results.append({"suite": name, "file": rel, "status": "missing",
                            "passed": 0, "failed": 0, "output": ""})
            continue
        try:
            proc = subprocess.run(
                [PY, str(path)], capture_output=True, text=True,
                timeout=1200, cwd=str(ROOT),
                encoding="utf-8", errors="replace",
            )
            out = (proc.stdout or "") + (proc.stderr or "")
            # 只打印摘要行，避免刷屏
            lines = out.splitlines()
            for line in lines:
                if ("[PASS]" in line or "[FAIL]" in line or "[SKIP]" in line
                        or line.startswith("通过") or line.startswith("总计")
                        or "全部通过" in line or "失败" in line
                        or line.startswith("写入")):
                    print("  " + line)
            passed = sum(1 for l in lines if "[PASS]" in l)
            failed = sum(1 for l in lines if "[FAIL]" in l)
            status = "pass" if proc.returncode == 0 else "fail"
            results.append({"suite": name, "file": rel, "status": status,
                            "passed": passed, "failed": failed,
                            "rc": proc.returncode})
            print(f"  → {status.upper()}（PASS {passed} / FAIL {failed}）")
        except subprocess.TimeoutExpired:
            print("  ✗ 超时")
            results.append({"suite": name, "file": rel, "status": "timeout",
                            "passed": 0, "failed": 0})

    print("\n" + "=" * 70)
    print("汇总")
    print("=" * 70)
    total_pass = sum(r["passed"] for r in results)
    total_fail = sum(r["failed"] for r in results)
    all_ok = all(r["status"] == "pass" for r in results)
    for r in results:
        mark = "✓" if r["status"] == "pass" else "✗"
        print(f"  {mark} {r['suite']:14s}  PASS {r['passed']:3d}  FAIL {r['failed']:3d}  [{r['status']}]")
    print(f"\n  合计：PASS {total_pass} / FAIL {total_fail}")
    print(f"  结论：{'全部通过' if all_ok else '存在失败项'}")

    out = ROOT / "tests" / "results_all.json"
    out.write_text(json.dumps({
        "run_at": datetime.now().isoformat(timespec="seconds"),
        "python": sys.version.split()[0],
        "total_passed": total_pass,
        "total_failed": total_fail,
        "all_pass": all_ok,
        "suites": results,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n写入 {out}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
