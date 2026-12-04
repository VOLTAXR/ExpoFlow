# -*- coding: utf-8 -*-
"""报告渲染子包：Word / Excel / PPT / PDF。

按需导入：只用 Word 就不需要安装 python-pptx。
"""
from __future__ import annotations

import importlib
from typing import Any

__all__ = ["docx", "xlsx", "pptx", "style"]


def available() -> dict[str, bool]:
    """探测各渲染器可用性（对应最小依赖安装原则）。"""
    checks = {
        "docx": ("docx", "python-docx"),
        "xlsx": ("openpyxl", "openpyxl"),
        "pptx": ("pptx", "python-pptx"),
    }
    out: dict[str, bool] = {}
    for key, (mod, _pkg) in checks.items():
        try:
            importlib.import_module(mod)
            out[key] = True
        except ImportError:
            out[key] = False
    return out


def missing_packages() -> list[str]:
    """返回缺失的 pip 包名，供安装脚本提示。"""
    pkg = {"docx": "python-docx", "xlsx": "openpyxl", "pptx": "python-pptx"}
    return [pkg[k] for k, ok in available().items() if not ok]


def __getattr__(name: str) -> Any:
    if name in ("docx", "xlsx", "pptx"):
        mod = importlib.import_module(f".{name}", __name__)
        globals()[name] = mod
        return mod
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
