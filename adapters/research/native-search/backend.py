# -*- coding: utf-8 -*-
"""Agent 原生联网搜索适配器（占位协议）。

核心不持有 Agent 私有实现：Agent 通过 CLI / MCP / 对话工具自行检索后，
把结果按统一结构交给核心。本适配器提供：
1. 统一的“外部结果导入”接口（import_result）
2. 从 stdio 读取外部 JSONL 结果的辅助函数

这样不同 Agent 不需要各自实现一个后端，只需产出标准结构。
"""
from __future__ import annotations

import json
from pathlib import Path

from expoflow import paths as P
from expoflow.research import FetchResult


SCHEMA_HINT = {
    "url": "原始链接",
    "final_url": "最终链接（重定向后）",
    "title": "页面标题",
    "text": "正文纯文本",
    "links": [{"text": "链接文字", "href": "链接地址"}],
    "tables": [[["单元格"]]],
    "backend": "来源后端标识，固定填 'agent_native'",
    "collected_at": "采集时间 ISO8601",
}


def import_result(payload: dict) -> FetchResult:
    """把 Agent 侧检索结果转换为核心标准结构。"""
    return FetchResult(
        ok=bool(payload.get("text") or payload.get("links")),
        backend="agent_native",
        url=payload.get("url", ""),
        final_url=payload.get("final_url"),
        title=payload.get("title"),
        text=payload.get("text", "") or "",
        links=payload.get("links", []) or [],
        tables=payload.get("tables", []) or [],
        http_status=payload.get("http_status"),
    )


def load_results(path: str | Path) -> list[FetchResult]:
    """从 JSONL/JSON 文件读取 Agent 产出的检索结果。"""
    p = Path(path)
    if not p.exists():
        return []
    text = p.read_text(encoding="utf-8")
    out: list[FetchResult] = []
    if p.suffix == ".jsonl":
        for line in text.splitlines():
            line = line.strip()
            if line:
                out.append(import_result(json.loads(line)))
    else:
        data = json.loads(text)
        items = data if isinstance(data, list) else [data]
        for item in items:
            out.append(import_result(item))
    return out


def write_result(path: str | Path, payload: dict) -> Path:
    """Agent 侧写结果到待导入目录。"""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                 encoding="utf-8")
    return p


def inbox_dir() -> Path:
    d = P.ROOT / "logs" / "agent-results"
    d.mkdir(parents=True, exist_ok=True)
    return d
