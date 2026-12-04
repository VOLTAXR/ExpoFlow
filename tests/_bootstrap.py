# -*- coding: utf-8 -*-
"""测试公共引导：确保任何平台、任何工作目录都能 import expoflow。

所有测试文件都应通过这里取得 ROOT，禁止再硬编码盘符路径。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# 本文件位于 <repo>/tests/_bootstrap.py
ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "core"
ADAPTERS = ROOT / "adapters"

for p in (str(CORE), str(ADAPTERS)):
    if p not in sys.path:
        sys.path.insert(0, p)

# 统一 Windows 控制台编码，避免 GBK 无法输出 ✔/▶ 等符号
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
os.environ.setdefault("PYTHONUTF8", "1")
try:  # Python 3.7+
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001 - 非 TTY/旧解释器忽略
    pass
