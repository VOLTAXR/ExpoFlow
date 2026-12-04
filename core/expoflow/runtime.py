# -*- coding: utf-8 -*-
"""运行模式与依赖自检。

对应需求第八节（三种运行模式）与第十二节（按需安装）。
不探测、不安装任何东西；只如实报告当前状态。
"""
from __future__ import annotations

import importlib
import platform
import sys
from typing import Any

from . import paths as P
from . import research

CORE_DEPS = ["yaml"]
OPTIONAL_DEPS = {
    "pandas": "数据统计与清洗（可选，标准库足够跑基础流程）",
    "openpyxl": "Excel 报告生成",
    "docx": "Word 报告生成（python-docx）",
    "pptx": "PPT 报告生成（python-pptx）",
    "XlsxWriter": "Excel 高级图表（可选，openpyxl 已够用）",
    "duckdb": "大文件 SQL 分析（可选）",
    "matplotlib": "图表图片（可选）",
    "pypdf": "PDF 读取（可选，或用 PyMuPDF）",
    "fitz": "PDF 读取（可选）",
    "playwright": "浏览器渲染检索（可选）",
}


def python_info() -> dict:
    return {
        "version": sys.version.split()[0],
        "executable": sys.executable,
        "platform": platform.platform(),
        "machine": platform.machine(),
    }


def dependency_status() -> dict:
    core: dict[str, bool] = {}
    for mod in CORE_DEPS:
        try:
            importlib.import_module(mod)
            core[mod] = True
        except ImportError:
            core[mod] = False
    optional: dict[str, dict] = {}
    for mod, why in OPTIONAL_DEPS.items():
        try:
            importlib.import_module(mod)
            optional[mod] = {"installed": True, "purpose": why}
        except ImportError:
            optional[mod] = {"installed": False, "purpose": why}
    return {"core": core, "optional": optional}


def platform_notes() -> list[str]:
    """跨平台路径与字体注意事项。"""
    notes: list[str] = []
    system = platform.system()
    if system == "Windows":
        notes.append("Windows：工作目录建议放在非系统盘；路径已通过 slugify 过滤非法字符。")
    elif system == "Darwin":
        notes.append("macOS：中文字体默认 PingFang SC；文档中已配置回退（Microsoft YaHei → PingFang SC）。")
    else:
        notes.append("Linux：生成含中文的 PDF 需安装中文字体（如 fonts-noto-cjk）。")
    if " " in str(P.ROOT):
        notes.append(f"当前工作区路径含空格：{P.ROOT}（已处理，但部分外部工具可能受影响）")
    return notes


def doctor() -> dict:
    """完整自检报告。返回结构化结果，CLI 与 CI 共用。"""
    caps = research.detect_capabilities()
    deps = dependency_status()
    render_avail = {}
    try:
        from . import render
        render_avail = render.available()
    except Exception:  # noqa: BLE001
        render_avail = {"docx": False, "xlsx": False, "pptx": False}

    checks = []

    def add(name: str, ok: bool, detail: str, blocking: bool = True) -> None:
        checks.append({"check": name, "ok": ok, "detail": detail,
                       "blocking": blocking})

    add("工作区根目录", P.ROOT.exists(), str(P.ROOT))
    add("可写", _writable(P.ROOT), str(P.ROOT))
    # 项目目录首次使用 new 时才创建；不存在不算异常，只要父目录可写即可
    proj_root = P.projects_root()
    add("项目目录",
        proj_root.exists() or _writable(proj_root.parent if proj_root.parent.exists() else P.ROOT),
        str(proj_root) + ("" if proj_root.exists() else "（首次使用 new 时自动创建）"))
    add("核心依赖 yaml", deps["core"].get("yaml", False),
        "PyYAML 未安装时使用内置默认配置（功能不受阻，但无法读取自定义 yaml）",
        blocking=False)
    add("Word 渲染", render_avail.get("docx", False), "python-docx")
    add("Excel 渲染", render_avail.get("xlsx", False), "openpyxl")
    add("PPT 渲染", render_avail.get("pptx", False), "python-pptx")

    online_backends = [b for b in caps["backends"]
                       if b["available"] and b["id"] != "local_files"]
    add("检索后端", bool(online_backends) or True,
        f"模式={caps['mode']}；可用在线后端={[b['id'] for b in online_backends] or '无（离线模式可用）'}")

    return {
        "expoflow_version": _version(),
        "generated_at": P.now_iso(),
        "python": python_info(),
        "root": str(P.ROOT),
        "mode": caps["mode"],
        "checks": checks,
        # 只有阻断项（blocking）才影响 ok：可选依赖缺失属降级，不算失败
        "ok": all(c["ok"] for c in checks if c.get("blocking", True)),
        "warnings": [c["check"] for c in checks
                     if not c["ok"] and not c.get("blocking", True)],
        "dependencies": deps,
        "render": render_avail,
        "research": caps,
        "platform_notes": platform_notes(),
    }


def _version() -> str:
    try:
        from . import __version__ as v
        return v
    except Exception:  # noqa: BLE001
        return "unknown"


def _writable(path) -> bool:
    import tempfile
    try:
        with tempfile.NamedTemporaryFile(dir=str(path), delete=True):
            return True
    except OSError:
        return False
