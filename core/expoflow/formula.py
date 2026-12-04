# -*- coding: utf-8 -*-
"""轻量 Excel 公式求值器（验收测试与 CI 用，不依赖 Excel / LibreOffice）。

支持本模型实际使用的公式子集：
- 数字、单元格引用（A1 / $B$14 / 'Sheet 名'!B14）
- 四则运算、括号、一元负号
- 区间引用 A1:A10（用于 SUM）
- 函数：SUM / IF / IFERROR / MAX / MIN / COUNT / ABS / ROUND
- 比较运算：= <> < > <= >=

设计为递归下降解析器，而不是正则替换，避免嵌套括号解析错乱。
未知内容一律抛 FormulaError，不静默返回 0。
"""
from __future__ import annotations

import re
from typing import Any


class FormulaError(ValueError):
    """公式无法解析或求值。"""


TOKEN_RE = re.compile(
    r"""
    \s*(?:
      (?P<sheet>'[^']+'!)
    | (?P<str>"(?:[^"]|"")*")
    | (?P<range>\$?[A-Z]{1,3}\$?\d+:\$?[A-Z]{1,3}\$?\d+)
    | (?P<ref>\$?[A-Z]{1,3}\$?\d+)
    | (?P<num>\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)
    | (?P<func>[A-Z_][A-Z0-9_.]*)\s*\(
    | (?P<op><>|<=|>=|[-+*/^(),<>=%&])
    | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
    )""",
    re.VERBOSE,
)


def _tokenize(text: str) -> list[tuple[str, str]]:
    pos, out = 0, []
    while pos < len(text):
        m = TOKEN_RE.match(text, pos)
        if not m or m.end() == m.start():
            if text[pos:].strip() == "":
                break
            raise FormulaError(f"无法识别的内容：{text[pos:pos + 40]!r}")
        kind = m.lastgroup
        out.append((kind, m.group(kind)))
        pos = m.end()
    return out


class FormulaEvaluator:
    """对一个 openpyxl workbook 求值。"""

    def __init__(self, wb):
        self.wb = wb
        self.cache: dict[str, Any] = {}
        self._resolving: set[str] = set()

    # -------------------------------------------------- 公共入口

    def cell_value(self, sheet_name: str, coord: str) -> Any:
        key = f"{sheet_name}!{coord}"
        if key in self.cache:
            return self.cache[key]
        if key in self._resolving:
            raise FormulaError(f"循环引用：{key}")
        self._resolving.add(key)
        try:
            ws = self.wb[sheet_name]
            raw = ws[coord].value
            if isinstance(raw, str) and raw.startswith("="):
                val = self.eval_formula(raw[1:], sheet_name)
            elif raw is None:
                val = 0.0
            elif isinstance(raw, (int, float)):
                val = float(raw)
            else:
                val = raw
            self.cache[key] = val
            return val
        finally:
            self._resolving.discard(key)

    def eval_formula(self, formula: str, sheet_name: str) -> Any:
        tokens = _tokenize(formula)
        if not tokens:
            return 0.0
        parser = _Parser(tokens, self, sheet_name)
        val = parser.parse_expression()
        parser.expect_end()
        return val

    def evaluate_sheet_rows(self, sheet_name: str, col: str,
                            label_col: str = "B") -> dict[str, Any]:
        """按标签列收集某列的计算结果，返回 {标签: 值}。

        注意：合并单元格在 openpyxl 中是 MergedCell，没有 column_letter，
        因此按坐标字符串判断列，而不是读列属性。
        """
        ws = self.wb[sheet_name]
        out: dict[str, Any] = {}
        max_row = ws.max_row or 0
        for row_idx in range(1, max_row + 1):
            label = ws[f"{label_col}{row_idx}"].value
            if not isinstance(label, str) or not label.strip():
                continue
            v = self.cell_value(sheet_name, f"{col}{row_idx}")
            out[label] = round(v, 4) if isinstance(v, (int, float)) else v
        return out

    def param_cell(self, key: str, sheet_name: str = "输入参数") -> str:
        """按参数键查“输入参数”表中的 B 列坐标。

        依赖 render.xlsx.PARAM_META 的中文标签，回归保护参数表结构。
        """
        try:
            from .render.xlsx import PARAM_META
        except ImportError as exc:  # pragma: no cover
            raise FormulaError(f"无法导入 PARAM_META：{exc}") from exc

        label = PARAM_META.get(key, (key, "", ""))[0]
        ws = self.wb[sheet_name]
        for row in ws.iter_rows(min_col=1, max_col=1):
            cell = row[0]
            if cell.value == label:
                return f"B{cell.row}"
        raise FormulaError(f"输入参数表中找不到参数：{key}（标签 {label}）")


class _Parser:
    def __init__(self, tokens: list[tuple[str, str]], ev: FormulaEvaluator,
                 sheet: str):
        self.t = tokens
        self.i = 0
        self.ev = ev
        self.sheet = sheet

    # -------------------------------------------------- 词法辅助

    def peek(self) -> tuple[str, str] | None:
        return self.t[self.i] if self.i < len(self.t) else None

    def next(self) -> tuple[str, str]:
        tok = self.peek()
        if tok is None:
            raise FormulaError("公式意外结束")
        self.i += 1
        return tok

    def expect_end(self) -> None:
        if self.i != len(self.t):
            raise FormulaError(f"公式有多余内容：{self.t[self.i:]}")

    def _eat_op(self, *ops: str) -> str | None:
        tok = self.peek()
        if tok and tok[0] == "op" and tok[1] in ops:
            self.i += 1
            return tok[1]
        return None

    # -------------------------------------------------- 语法层（优先级由低到高）

    def parse_expression(self) -> Any:
        return self.parse_compare()

    def parse_compare(self) -> Any:
        left = self.parse_additive()
        op = self._eat_op("=", "<>", "<", ">", "<=", ">=")
        if not op:
            return left
        right = self.parse_additive()
        return {
            "=": left == right, "<>": left != right,
            "<": left < right, ">": left > right,
            "<=": left <= right, ">=": left >= right,
        }[op]

    def parse_additive(self) -> Any:
        left = self.parse_multiplicative()
        while True:
            op = self._eat_op("+", "-", "&")
            if not op:
                return left
            right = self.parse_multiplicative()
            if op == "+":
                left = _num(left) + _num(right)
            elif op == "-":
                left = _num(left) - _num(right)
            else:
                left = f"{left}{right}"

    def parse_multiplicative(self) -> Any:
        left = self.parse_unary()
        while True:
            op = self._eat_op("*", "/", "%")
            if not op:
                return left
            if op == "%":
                left = _num(left) / 100.0
                continue
            right = self.parse_unary()
            if op == "*":
                left = _num(left) * _num(right)
            else:
                r = _num(right)
                left = 0.0 if r == 0 else _num(left) / r

    def parse_unary(self) -> Any:
        if self._eat_op("-"):
            return -_num(self.parse_unary())
        if self._eat_op("+"):
            return _num(self.parse_unary())
        return self.parse_power()

    def parse_power(self) -> Any:
        base = self.parse_primary()
        if self._eat_op("^"):
            return _num(base) ** _num(self.parse_unary())
        return base

    def parse_primary(self) -> Any:
        tok = self.next()
        kind, text = tok

        if kind == "num":
            return float(text)

        if kind == "str":
            # Excel 字符串用双引号，内部 "" 表示一个双引号
            return text[1:-1].replace('""', '"')

        if kind == "op" and text == "(":
            val = self.parse_expression()
            if not self._eat_op(")"):
                raise FormulaError("缺少右括号")
            return val

        if kind == "sheet":
            sheet = text[:-1].strip("'")
            nxt = self.peek()
            if not nxt or nxt[0] not in ("ref", "range", "num"):
                raise FormulaError(f"工作表引用后缺少单元格：{text}")
            return self._resolve_in_sheet(sheet)

        if kind == "range":
            return self._range_values(text, self.sheet)

        if kind == "ref":
            return self.ev.cell_value(self.sheet, text.replace("$", ""))

        if kind == "func":
            return self._call_func(text.upper())

        raise FormulaError(f"无法解析的记号：{kind}={text}")

    def _resolve_in_sheet(self, sheet: str) -> Any:
        tok = self.next()
        if tok[0] == "ref":
            return self.ev.cell_value(sheet, tok[1].replace("$", ""))
        if tok[0] == "range":
            return self._range_values(tok[1], sheet)
        raise FormulaError(f"无法解析跨表引用：{tok}")

    # -------------------------------------------------- 区间

    def _range_values(self, text: str, sheet: str) -> list[Any]:
        a, b = text.split(":")
        c1, r1 = _split_ref(a)
        c2, r2 = _split_ref(b)
        ws = self.ev.wb[sheet]
        vals: list[Any] = []
        col_lo, col_hi = sorted((_col_num(c1), _col_num(c2)))
        row_lo, row_hi = sorted((r1, r2))
        for row in range(row_lo, row_hi + 1):
            for col in range(col_lo, col_hi + 1):
                coord = f"{_col_letter(col)}{row}"
                vals.append(self.ev.cell_value(sheet, coord))
        return vals

    # -------------------------------------------------- 函数

    def _call_func(self, name: str) -> Any:
        args: list[list[Any]] = []
        current: list[Any] = []
        if self._eat_op(")"):
            return self._apply(name, [])
        while True:
            current.append(self.parse_expression())
            if self._eat_op(","):
                args.append(current)
                current = []
                continue
            if self._eat_op(")"):
                args.append(current)
                break
            raise FormulaError(f"函数 {name} 参数解析失败")
        flat_args = [a[0] if len(a) == 1 else a for a in args]
        return self._apply(name, flat_args)

    @staticmethod
    def _apply(name: str, args: list[Any]) -> Any:
        def flat(x: Any) -> list[Any]:
            return x if isinstance(x, list) else [x]

        if name == "SUM":
            total = 0.0
            for a in args:
                for v in flat(a):
                    if isinstance(v, (int, float)):
                        total += float(v)
            return total

        if name == "MAX":
            nums = [float(v) for a in args for v in flat(a)
                    if isinstance(v, (int, float))]
            return max(nums) if nums else 0.0

        if name == "MIN":
            nums = [float(v) for a in args for v in flat(a)
                    if isinstance(v, (int, float))]
            return min(nums) if nums else 0.0

        if name == "COUNT":
            return float(sum(1 for a in args for v in flat(a)
                             if isinstance(v, (int, float))))

        if name == "ABS":
            return abs(_num(args[0])) if args else 0.0

        if name == "ROUND":
            if not args:
                return 0.0
            digits = int(_num(args[1])) if len(args) > 1 else 0
            return round(_num(args[0]), digits)

        if name == "IF":
            if len(args) < 2:
                raise FormulaError("IF 参数不足")
            cond = args[0]
            truth = bool(cond) if not isinstance(cond, str) else bool(cond)
            branch = args[1] if truth else (args[2] if len(args) > 2 else 0.0)
            return branch

        if name == "IFERROR":
            if not args:
                return 0.0
            val = args[0]
            fallback = args[1] if len(args) > 1 else 0.0
            # 解析阶段已求值；数值错误（如除零得 0）无法回传，直接返回值
            return fallback if isinstance(val, FormulaError) else val

        raise FormulaError(f"不支持的函数：{name}")


# ---------------------------------------------------------------- 工具

def _num(v: Any) -> float:
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v.strip())
        except ValueError as exc:
            raise FormulaError(f"非数值：{v!r}") from exc
    raise FormulaError(f"非数值类型：{type(v)}")


def _split_ref(ref: str) -> tuple[str, int]:
    m = re.match(r"^\$?([A-Z]{1,3})\$?(\d+)$", ref)
    if not m:
        raise FormulaError(f"非法引用：{ref}")
    return m.group(1), int(m.group(2))


def _col_num(letters: str) -> int:
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - ord("A") + 1)
    return n


def _col_letter(n: int) -> str:
    s = ""
    while n > 0:
        n, rem = divmod(n - 1, 26)
        s = chr(ord("A") + rem) + s
    return s
