# -*- coding: utf-8 -*-
"""ExpoFlow 核心包。

核心业务逻辑与 Agent 无关：CLI、MCP、Skills、任何 Agent 都通过这里调用。

顶层 API（稳定契约）：
    import expoflow as ef
    ef.paths.ROOT                 工作区根目录（自动探测）
    ef.research.fetch(url)        统一检索（自动路由与降级）
    ef.data.Ledger(project_id)    数据台账
    ef.model.run_model(params)    商业测算
    ef.workflow.Workflow(pid)     工作流引擎
    ef.render.*                   报告生成
"""
from __future__ import annotations

import importlib
from typing import Any

__version__ = "0.3.0a0"
__version_info__ = (0, 3, 0, "alpha")
__status__ = "alpha"
__all__ = [
    "paths", "research", "data", "model", "workflow", "render",
    "extract", "audit", "stages", "deliver", "sources", "style",
    "formula", "runtime", "pipeline", "version",
]


def version() -> str:
    return __version__


def __getattr__(name: str) -> Any:
    if name in __all__ and name not in ("version",):
        mod = importlib.import_module(f".{name}", __name__)
        globals()[name] = mod
        return mod
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
