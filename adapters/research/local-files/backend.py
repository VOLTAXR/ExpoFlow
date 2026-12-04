# -*- coding: utf-8 -*-
"""本地资料适配器（离线模式核心）。

支持读取用户提供的 PDF / Word / Excel / CSV / TXT / Markdown / 图片。

设计原则：
- 只读 knowledge/inbox 下的资料，不外传。
- 缺依赖时降级而不是报错：例如没装 PyMuPDF 就读不了 PDF，但 txt/md/csv 仍可用。
- 离线模式绝不伪造实时调研结果：所有数据标记为 user_provided 来源。

依赖（按需，不强制）：
  PDF  -> pypdf 或 PyMuPDF（任一即可）
  Word -> python-docx
  Excel-> openpyxl
  图片 -> 仅记录元数据，OCR 需外部工具（不默认启用）
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from expoflow import paths as P
from expoflow.research import Backend, BackendStatus, FetchResult, register


TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".log"}
DOC_SUFFIXES = {".pdf", ".docx", ".doc", ".xlsx", ".xlsm", ".pptx"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}


def inbox_dir() -> Path:
    d = P.ROOT / "knowledge" / "inbox"
    d.mkdir(parents=True, exist_ok=True)
    return d


def inventory() -> dict:
    """清点本地资料，供 doctor / 安装脚本展示。"""
    d = inbox_dir()
    files = [f for f in d.rglob("*") if f.is_file()]
    by_type: dict[str, int] = {}
    for f in files:
        by_type[f.suffix.lower()] = by_type.get(f.suffix.lower(), 0) + 1
    return {
        "inbox": str(d),
        "count": len(files),
        "by_suffix": by_type,
        "readable_now": [f.name for f in files
                         if f.suffix.lower() in TEXT_SUFFIXES][:20],
        "needs_dependency": [f.name for f in files
                             if f.suffix.lower() in DOC_SUFFIXES][:20],
    }


def read_text_file(path: Path) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return path.read_text(encoding=enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return path.read_text(encoding="utf-8", errors="replace")


def read_csv_file(path: Path, max_rows: int = 2000) -> str:
    rows: list[list[str]] = []
    with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as fh:
        reader = csv.reader(fh)
        for i, row in enumerate(reader):
            if i >= max_rows:
                break
            rows.append(row)
    return "\n".join("\t".join(r) for r in rows)


def read_pdf(path: Path) -> str:
    """优先 pypdf，其次 PyMuPDF。都不可用时抛 ImportError 由上层降级。"""
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    except ImportError:
        pass
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(str(path))
        try:
            return "\n".join(page.get_text() for page in doc)
        finally:
            doc.close()
    except ImportError as exc:
        raise ImportError(
            "读取 PDF 需要 pypdf 或 PyMuPDF：pip install pypdf"
        ) from exc


def read_docx(path: Path) -> str:
    from docx import Document
    d = Document(str(path))
    parts = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            parts.append("\t".join(c.text for c in row.cells))
    return "\n".join(parts)


def read_xlsx(path: Path) -> str:
    from openpyxl import load_workbook
    wb = load_workbook(str(path), data_only=True)
    parts: list[str] = []
    for ws in wb.worksheets:
        parts.append(f"# sheet: {ws.title}")
        for row in ws.iter_rows(values_only=True):
            if any(v is not None for v in row):
                parts.append("\t".join("" if v is None else str(v) for v in row))
    return "\n".join(parts)


def read_pptx(path: Path) -> str:
    from pptx import Presentation
    pr = Presentation(str(path))
    parts: list[str] = []
    for i, slide in enumerate(pr.slides, start=1):
        parts.append(f"# slide {i}")
        for sh in slide.shapes:
            if sh.has_text_frame and sh.text_frame.text.strip():
                parts.append(sh.text_frame.text)
    return "\n".join(parts)


class LocalFilesBackend(Backend):
    id = "local_files"
    label = "本地资料（离线）"
    requires_network = False

    def probe(self) -> BackendStatus:
        inv = inventory()
        return BackendStatus(
            self.id, self.label, True,
            f"knowledge/inbox 可用，当前 {inv['count']} 个文件",
            detail=inv,
        )

    def fetch(self, url: str, *, extract: str = "text",
              timeout_ms: int = 45000, **kwargs: Any) -> FetchResult:
        raw = url[len("file://"):] if url.startswith("file://") else url
        candidate = Path(raw)
        if not candidate.is_absolute():
            candidate = inbox_dir() / raw
        if not candidate.exists():
            return FetchResult(False, self.id, url,
                               error=f"本地文件不存在：{candidate}")
        suffix = candidate.suffix.lower()
        try:
            if suffix in (".csv", ".tsv"):
                text = read_csv_file(candidate)
            elif suffix in (".pdf",):
                text = read_pdf(candidate)
            elif suffix in (".docx",):
                text = read_docx(candidate)
            elif suffix in (".xlsx", ".xlsm"):
                text = read_xlsx(candidate)
            elif suffix in (".pptx",):
                text = read_pptx(candidate)
            elif suffix in IMAGE_SUFFIXES:
                return FetchResult(
                    False, self.id, url,
                    error=(f"图片 {candidate.name} 需要 OCR 才能取文本。"
                           "离线模式默认不做 OCR；请提供文本版或启用外部 OCR 工具。"),
                )
            elif suffix == ".json":
                data = json.loads(read_text_file(candidate))
                text = json.dumps(data, ensure_ascii=False, indent=2)
            else:
                text = read_text_file(candidate)
        except ImportError as exc:
            return FetchResult(False, self.id, url,
                               error=f"缺少可选依赖：{exc}")
        except Exception as exc:  # noqa: BLE001
            return FetchResult(False, self.id, url,
                               error=f"{type(exc).__name__}: {exc}")

        return FetchResult(
            True, self.id, url, final_url=str(candidate),
            title=candidate.name, text=text[:200000],
        )


def list_offline_documents() -> list[dict]:
    """列出可离线分析的资料及其可读性。"""
    out = []
    for f in sorted(inbox_dir().rglob("*")):
        if not f.is_file():
            continue
        suffix = f.suffix.lower()
        if suffix in TEXT_SUFFIXES:
            readable, reason = True, "直接可读"
        elif suffix == ".pdf":
            try:
                import pypdf  # noqa: F401
                readable, reason = True, "pypdf 可用"
            except ImportError:
                try:
                    import fitz  # noqa: F401
                    readable, reason = True, "PyMuPDF 可用"
                except ImportError:
                    readable, reason = False, "需要 pypdf 或 PyMuPDF"
        elif suffix == ".docx":
            try:
                import docx  # noqa: F401
                readable, reason = True, "python-docx 可用"
            except ImportError:
                readable, reason = False, "需要 python-docx"
        elif suffix in (".xlsx", ".xlsm"):
            try:
                import openpyxl  # noqa: F401
                readable, reason = True, "openpyxl 可用"
            except ImportError:
                readable, reason = False, "需要 openpyxl"
        elif suffix == ".pptx":
            try:
                import pptx  # noqa: F401
                readable, reason = True, "python-pptx 可用"
            except ImportError:
                readable, reason = False, "需要 python-pptx"
        elif suffix in IMAGE_SUFFIXES:
            readable, reason = False, "图片需 OCR"
        else:
            readable, reason = False, "不支持的类型"
        out.append({"file": str(f), "name": f.name, "suffix": suffix,
                    "readable": readable, "reason": reason,
                    "size": f.stat().st_size})
    return out


register(LocalFilesBackend())
