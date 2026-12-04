# -*- coding: utf-8 -*-
"""JSON Schema 校验：确认 schemas/*.json 合法，且台账数据符合契约。

不依赖 jsonschema 包，用手写校验器覆盖本项目用到的关键字。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

_BOOT = Path(__file__).resolve().parents[1]
if str(_BOOT) not in sys.path:
    sys.path.insert(0, str(_BOOT))
import _bootstrap  # noqa: E402,F401  统一 ROOT 与编码
ROOT = _bootstrap.ROOT

SCHEMA_DIR = ROOT / "schemas"
FAILURES: list[str] = []


def fail(msg: str) -> None:
    FAILURES.append(msg)
    print(f"  ✗ {msg}")


def ok(msg: str) -> None:
    print(f"  ✓ {msg}")


# ---------------------------------------------------------------- 基础校验

def check_schema_structure(path: Path) -> None:
    print(f"\n▸ {path.name}")
    try:
        schema = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        fail(f"JSON 解析失败：{exc}")
        return

    if "$schema" not in schema:
        fail("缺少 $schema")
    if "type" not in schema:
        fail("缺少 type")
    if schema.get("type") == "object" and "properties" not in schema:
        fail("object 类型缺少 properties")

    props = schema.get("properties", {})
    required = schema.get("required", [])
    # required 必须都出现在 properties 中
    for r in required:
        if r not in props:
            fail(f"required 中的 {r} 未在 properties 定义")

    # enum 与 type 冲突检查
    for name, spec in props.items():
        if "enum" in spec and "type" in spec:
            for v in spec["enum"]:
                if v is None and spec["type"] != "null":
                    # 允许 [type, "null"] 形式，纯 type 时不该有 null enum
                    if not isinstance(spec["type"], list) or "null" not in spec["type"]:
                        fail(f"{name}: enum 含 null 但 type 不允许 null")

    ok(f"结构合法（{len(props)} 个属性，{len(required)} 个必填）")


# ---------------------------------------------------------------- 数据校验

def validate_datum(schema: dict, datum: dict, label: str = "") -> list[str]:
    """按 schema 校验单条数据。返回错误列表。"""
    errs: list[str] = []
    props = schema.get("properties", {})

    for r in schema.get("required", []):
        if r not in datum:
            errs.append(f"缺少必填字段 {r}")

    if schema.get("additionalProperties") is False:
        for k in datum:
            if k not in props:
                errs.append(f"不允许的字段 {k}")

    for name, spec in props.items():
        if name not in datum:
            continue
        val = datum[name]
        types = spec.get("type")
        if types is None:
            continue
        types = [types] if isinstance(types, str) else list(types)

        if val is None:
            if "null" not in types:
                errs.append(f"{name}: 不允许 null")
            continue

        tmap = {
            "string": str, "number": (int, float), "integer": int,
            "boolean": bool, "object": dict, "array": list,
        }
        if not any(t in tmap and isinstance(val, tmap[t]) for t in types):
            errs.append(f"{name}: 类型不符（期望 {types}，实际 {type(val).__name__}）")

        if "enum" in spec and val not in spec["enum"]:
            errs.append(f"{name}: {val!r} 不在枚举内")

        if isinstance(val, str):
            import re
            if "pattern" in spec:
                if not re.search(spec["pattern"], val):
                    errs.append(f"{name}: 不匹配 pattern {spec['pattern']}")
            if "minLength" in spec and len(val) < spec["minLength"]:
                errs.append(f"{name}: 长度小于 {spec['minLength']}")
            if "maxLength" in spec and len(val) > spec["maxLength"]:
                errs.append(f"{name}: 长度大于 {spec['maxLength']}")

    return [f"{label}: {e}" if label else e for e in errs]


def check_datum_schema() -> None:
    path = SCHEMA_DIR / "datum.schema.json"
    if not path.exists():
        fail("datum.schema.json 不存在")
        return
    schema = json.loads(path.read_text(encoding="utf-8"))

    print("\n▸ 校验真实台账数据")
    import expoflow as ef
    from expoflow import paths as P
    projects = P.list_projects()
    if not projects:
        print("  · 无项目可校验，跳过")
        return

    checked = 0
    for pid in projects[:5]:
        ledger_path = P.projects_root() / pid / "sources.json"
        if not ledger_path.exists():
            continue
        data = json.loads(ledger_path.read_text(encoding="utf-8"))
        rows = data.get("data", []) if isinstance(data, dict) else data
        for row in rows[:50]:
            errs = validate_datum(schema, row, f"{pid}/{row.get('data_id')}")
            for e in errs:
                fail(e)
            checked += 1
    if checked:
        ok(f"校验 {checked} 条真实数据")

    # 负向测试：故意违规必须被检出
    print("\n▸ 负向测试（应被拒绝）")
    bad_cases = [
        ({"metric": "测试"}, "缺必填字段"),
        ({**{k: "x" for k in schema["required"]},
          "category": "not_a_category"}, "非法枚举"),
    ]
    for datum, desc in bad_cases:
        errs = validate_datum(schema, datum)
        if errs:
            ok(f"正确拒绝：{desc}")
        else:
            fail(f"未拒绝违规数据：{desc}")


def main() -> int:
    print("ExpoFlow Schema 校验")
    print("=" * 60)
    schemas = sorted(SCHEMA_DIR.glob("*.json"))
    if not schemas:
        fail("未找到任何 schema")
    for s in schemas:
        check_schema_structure(s)

    check_datum_schema()

    print("\n" + "=" * 60)
    if FAILURES:
        print(f"失败 {len(FAILURES)} 项")
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
