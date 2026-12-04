# -*- coding: utf-8 -*-
"""Excel 公式求值器测试。

验证 expoflow.formula 的递归下降解析器能正确处理
嵌套括号、字符串字面量、区间、函数与比较运算。
"""
from __future__ import annotations

import sys
from pathlib import Path

_BOOT = Path(__file__).resolve().parents[1]
if str(_BOOT) not in sys.path:
    sys.path.insert(0, str(_BOOT))
import _bootstrap  # noqa: E402,F401  统一 ROOT 与编码
ROOT = _bootstrap.ROOT

from expoflow.formula import FormulaError, _Parser, _tokenize  # noqa: E402
import expoflow.formula as F  # noqa: E402

RESULTS: list[dict] = []


def record(cid: str, name: str, ok: bool, detail: str) -> None:
    RESULTS.append({"id": cid, "name": name, "status": "pass" if ok else "fail",
                    "detail": detail})
    print(f"[{'PASS' if ok else 'FAIL'}] {cid} {name}")
    print(f"       {detail}")


class FakeWorkbook:
    """最小 workbook 替身，用于隔离测试。"""

    def __init__(self, sheets: dict[str, dict[str, object]]):
        self.sheets = sheets

    def __getitem__(self, name: str):
        return _FakeSheet(self, name)


class _FakeSheet:
    def __init__(self, wb: FakeWorkbook, name: str):
        self.wb = wb
        self.title = name

    def __getitem__(self, coord: str):
        return _FakeCell(self.wb.sheets[self.title].get(coord))


class _FakeCell:
    def __init__(self, value):
        self.value = value


def evaluate(formula: str, cells: dict | None = None, sheet: str = "S") -> object:
    wb = FakeWorkbook({sheet: cells or {}})
    ev = F.FormulaEvaluator(wb)
    return ev.eval_formula(formula, sheet)


# ---------------------------------------------------------------- F01 基础运算

def f01_arithmetic() -> None:
    cases = [
        ("1+2", 3),
        ("10-3", 7),
        ("4*5", 20),
        ("10/4", 2.5),
        ("2+3*4", 14),
        ("(2+3)*4", 20),
        ("-5+3", -2),
        ("2^3", 8),
        ("50%", 0.5),
        ("1+2*3-4/2", 5),
    ]
    bad = []
    for expr, expect in cases:
        try:
            got = evaluate(expr)
        except Exception as exc:  # noqa: BLE001
            bad.append(f"{expr} → 异常 {exc}")
            continue
        if abs(float(got) - expect) > 1e-9:
            bad.append(f"{expr} → {got}（期望 {expect}）")
    record("F01", "四则运算与优先级", not bad,
           f"{len(cases)} 个表达式，错误 {len(bad)}" if not bad else "; ".join(bad))


# ---------------------------------------------------------------- F02 单元格引用

def f02_references() -> None:
    cells = {"A1": 10, "B2": 5, "C3": 4}
    cases = [
        ("A1+B2", 15),
        ("$A$1*2", 20),
        ("A1/B2", 2),
        ("A1+B2*C3", 30),
    ]
    bad = []
    for expr, expect in cases:
        try:
            got = evaluate(expr, cells)
        except Exception as exc:  # noqa: BLE001
            bad.append(f"{expr} → {exc}")
            continue
        if abs(float(got) - expect) > 1e-9:
            bad.append(f"{expr} → {got}（期望 {expect}）")
    record("F02", "单元格引用（含绝对引用）", not bad,
           f"{len(cases)} 个，错误 {len(bad)}" if not bad else "; ".join(bad))


# ---------------------------------------------------------------- F03 嵌套括号

def f03_nested_parens() -> None:
    """嵌套括号与条件分支。

    注意 A3=0 为真，所以 IF(A3=0, 0, ...) 走第一分支是正确行为；
    这里同时用 A3=1 的场景验证走 ELSE 分支的嵌套是否为正确值。
    """
    # 场景一：A3=0 → 走真分支（返回 0）
    cells_true = {"A1": 10, "A2": 1800, "A3": 0}
    # 场景二：A3=1 → 走假分支（计算嵌套表达式）
    cells_false = {"A1": 10, "A2": 1800, "A3": 1}

    cases = [
        ("IF(A3=0,0,(A1/(2))/A2)", cells_true, 0.0),
        ("IF(A3=0,0,(A1/(2))/A2)", cells_false, 10 / 2 / 1800),
        ("IF(A3=0,0,IF(A1>5,1,2))", cells_true, 0.0),
        ("IF(A3=0,0,IF(A1>5,1,2))", cells_false, 1.0),
        ("((1+2)*(3+4))", None, 21.0),
        ("IF((A1-5)>3,(A1*2),(A1/2))", {"A1": 10}, 20.0),
        ("IF((A1-5)>3,(A1*2),(A1/2))", {"A1": 6}, 3.0),
    ]
    bad = []
    for expr, cells, expect in cases:
        try:
            got = evaluate(expr, cells or {})
        except Exception as exc:  # noqa: BLE001
            bad.append(f"{expr} → {exc}")
            continue
        if abs(float(got) - expect) > 1e-9:
            bad.append(f"{expr} (A3={cells.get('A3') if cells else '-'}) → {got}（期望 {expect}）")
    record("F03", "嵌套括号与条件分支", not bad,
           f"{len(cases)} 个，错误 {len(bad)}" if not bad else "; ".join(bad))


# ---------------------------------------------------------------- F04 字符串

def f04_strings() -> None:
    cells = {"A1": 100}
    cases = [
        ('IF(A1>0,"盈利","亏损")', "盈利"),
        ('IF(A1<0,"盈利","亏损")', "亏损"),
        ('IF(A1=0,"x","y")', "y"),
    ]
    bad = []
    for expr, expect in cases:
        try:
            got = evaluate(expr, cells)
        except Exception as exc:  # noqa: BLE001
            bad.append(f"{expr} → {exc}")
            continue
        if got != expect:
            bad.append(f"{expr} → {got!r}（期望 {expect!r}）")
    record("F04", "字符串字面量", not bad,
           f"{len(cases)} 个，错误 {len(bad)}" if not bad else "; ".join(bad))


# ---------------------------------------------------------------- F05 聚合函数

def f05_aggregates() -> None:
    cells = {"A1": 1, "A2": 2, "A3": 3, "A4": 4}
    cases = [
        ("SUM(A1:A4)", 10),
        ("SUM(A1,A2,A3)", 6),
        ("MAX(A1:A4)", 4),
        ("MIN(A1:A4)", 1),
        ("COUNT(A1:A4)", 4),
        ("ABS(-7)", 7),
        ("ROUND(3.14159,2)", 3.14),
        ("SUM(A1:A4)+MAX(A1:A4)", 14),
    ]
    bad = []
    for expr, expect in cases:
        try:
            got = evaluate(expr, cells)
        except Exception as exc:  # noqa: BLE001
            bad.append(f"{expr} → {exc}")
            continue
        if abs(float(got) - expect) > 1e-9:
            bad.append(f"{expr} → {got}（期望 {expect}）")
    record("F05", "聚合函数与区间", not bad,
           f"{len(cases)} 个，错误 {len(bad)}" if not bad else "; ".join(bad))


# ---------------------------------------------------------------- F06 比较

def f06_comparison() -> None:
    cells = {"A1": 5}
    cases = [
        ("IF(A1=5,1,0)", 1),
        ("IF(A1<>5,1,0)", 0),
        ("IF(A1>3,1,0)", 1),
        ("IF(A1<3,1,0)", 0),
        ("IF(A1>=5,1,0)", 1),
        ("IF(A1<=4,1,0)", 0),
    ]
    bad = []
    for expr, expect in cases:
        try:
            got = evaluate(expr, cells)
        except Exception as exc:  # noqa: BLE001
            bad.append(f"{expr} → {exc}")
            continue
        if float(got) != expect:
            bad.append(f"{expr} → {got}（期望 {expect}）")
    record("F06", "比较运算", not bad,
           f"{len(cases)} 个，错误 {len(bad)}" if not bad else "; ".join(bad))


# ---------------------------------------------------------------- F07 错误处理

def f07_errors() -> None:
    cells = {"A1": 10, "A2": 0}
    # 除零应得 0（Excel 的 IFERROR 风格），不崩溃
    safe_div_ok = False
    try:
        v = evaluate("A1/A2", cells)
        safe_div_ok = float(v) == 0.0
    except Exception:  # noqa: BLE001
        safe_div_ok = False

    # 未知函数必须报错，不静默返回 0
    unknown_raises = False
    try:
        evaluate("NOTAFUNC(1,2)")
    except FormulaError:
        unknown_raises = True
    except Exception:  # noqa: BLE001
        unknown_raises = False

    # 循环引用必须报错
    cycle_raises = False
    try:
        evaluate("A1+1", {"A1": "=A1+1"})
    except Exception:  # noqa: BLE001
        cycle_raises = True

    ok = safe_div_ok and unknown_raises and cycle_raises
    record("F07", "错误处理（除零/未知函数/循环引用）", ok,
           f"除零得0={safe_div_ok}；未知函数报错={unknown_raises}；循环引用报错={cycle_raises}")


# ---------------------------------------------------------------- F08 真实模型公式

def f08_real_model_formula() -> None:
    """用交付 Excel 里真实出现的复杂公式测试。

    不再依赖"本地已有生成好的 xlsx"（CI 上没有 projects/）：
    找不到现成文件时，用真实渲染器现场生成一份模型再求值。
    """
    tmp = None
    try:
        from openpyxl import load_workbook

        candidates = list((ROOT / "projects").glob("*/07-交付文件/*.xlsx"))
        if candidates:
            xlsx = candidates[0]
        else:
            # 现场生成：与 deliver 阶段完全相同的渲染路径（CI 上没有 projects/）
            import os as _os
            import tempfile
            from expoflow import model as M
            from expoflow.render import xlsx as XLSX

            params = dict(M.DEFAULT_PARAMS)
            params.update({"city": "苏州", "mall": "公式测试",
                           "city_population_wan": 1304.77,
                           "city_gdp_yi": 27695.1,
                           "mall_daily_footfall": 25000.0})
            mr = M.run_model(params)
            fd, path = tempfile.mkstemp(suffix=".xlsx")
            _os.close(fd)
            tmp = Path(path)
            xm = XLSX.ExcelModel("公式测试模型", mr["params"])
            xm.fill_sensitivity(mr.get("sensitivity", []))
            xm.add_data_sheet([])
            xm.add_notes_sheet(["测试用"])
            xm.save(tmp)
            xlsx = tmp

        wb = load_workbook(str(xlsx))
        ws = wb["情景测算"]
        ev = F.FormulaEvaluator(wb)

        formulas = [c.value for row in ws.iter_rows() for c in row
                    if isinstance(c.value, str) and c.value.startswith("=")]
        if not formulas:
            record("F08", "真实模型公式求值", False, "情景测算表无公式")
            return

        # 对每个公式求值，不能抛异常
        errors = []
        for f_str in formulas:
            try:
                ev.eval_formula(f_str[1:], "情景测算")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{f_str[:50]} → {exc}")

        # 关键指标应为数值
        vals = ev.evaluate_sheet_rows("情景测算", "D")
        profit = vals.get("税前利润")
        revenue = vals.get("收入合计")
        numeric_ok = isinstance(profit, (int, float)) and isinstance(revenue, (int, float))

        ok = not errors and numeric_ok
        record("F08", "真实模型公式求值", ok,
               f"{len(formulas)} 个公式，异常 {len(errors)}；利润={profit}，收入={revenue}",
               )
        if errors:
            print("       错误样例：", errors[:3])
    except Exception as exc:  # noqa: BLE001
        record("F08", "真实模型公式求值", False, f"{type(exc).__name__}: {exc}")
    finally:
        if tmp is not None:
            try:
                tmp.unlink()
            except OSError:
                pass


CASES = [f01_arithmetic, f02_references, f03_nested_parens, f04_strings,
         f05_aggregates, f06_comparison, f07_errors, f08_real_model_formula]


def main() -> int:
    print("ExpoFlow Excel 公式求值器测试")
    print("=" * 60)
    for fn in CASES:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            import traceback
            record(fn.__name__, fn.__name__, False, f"{type(exc).__name__}: {exc}")
            traceback.print_exc()
    passed = sum(1 for r in RESULTS if r["status"] == "pass")
    failed = len(RESULTS) - passed
    print("=" * 60)
    print(f"通过 {passed} / 失败 {failed}（共 {len(RESULTS)}）")

    import json
    from datetime import datetime
    out = ROOT / "tests" / "results_formula.json"
    out.write_text(json.dumps({
        "run_at": datetime.now().isoformat(timespec="seconds"),
        "passed": passed, "failed": failed, "results": RESULTS,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"写入 {out}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
