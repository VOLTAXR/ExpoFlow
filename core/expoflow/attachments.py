# -*- coding: utf-8 -*-
"""公报附件（PDF / DOCX / DOC / TXT）文本抽取。

背景（v0.3.0）：
部分省市统计局把公报正文放在附件里，网页只剩标题与下载链接
（典型：广东省统计局，页面正文 ~2KB 且全是导航）。本模块负责：

1. 从 HTML 中找出附件链接；
2. 下载（限制大小与类型）；
3. 抽取纯文本，交给 ``bulletin`` 解析。

依赖是可选的：
- PDF  → ``pypdf``（不装则该类型标记 unavailable，不影响其它流程）
- DOCX → ``python-docx``
- TXT/MD/CSV → 标准库

扫描件 PDF（整页都是图片）没有文本层，抽取结果会接近空字符串，
此时会明确报告 ``reason="扫描件无文本层，需 OCR"``，绝不返回伪造文本。
"""
from __future__ import annotations

import io
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ATTACH_SUFFIXES = (".pdf", ".docx", ".doc", ".txt", ".md")
MAX_BYTES = 40 * 1024 * 1024      # 单个附件上限，防止误下大文件
MIN_TEXT_CHARS = 200              # 低于此长度视为"没抽到正文"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


@dataclass
class Attachment:
    url: str
    text: str = ""
    ok: bool = False
    reason: str = ""
    kind: str = ""
    bytes: int = 0


@dataclass
class AttachmentResult:
    items: list[Attachment] = field(default_factory=list)
    best_text: str = ""
    best_url: str = ""
    reason: str = ""

    @property
    def ok(self) -> bool:
        return bool(self.best_text)


def find_links(html: str, base_url: str) -> list[str]:
    """从 HTML 中挑出附件链接（绝对化、去重、保序）。"""
    from urllib.parse import urljoin

    if not html:
        return []
    seen: list[str] = []
    pat = re.compile(r'(?:href|src)\s*=\s*["\']([^"\']+)["\']', re.I)
    for m in pat.finditer(html):
        href = m.group(1).strip()
        low = href.lower().split("?")[0]
        if not low.endswith(ATTACH_SUFFIXES):
            continue
        full = urljoin(base_url, href)
        if full not in seen:
            seen.append(full)
    return seen


def _download(url: str, timeout_s: int = 180) -> tuple[bytes, str]:
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "*/*",
        "Accept-Language": "zh-CN,zh;q=0.9",
    })
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        raw = resp.read(MAX_BYTES + 1)
        ctype = resp.headers.get("Content-Type", "")
    if len(raw) > MAX_BYTES:
        raise ValueError(f"附件超过 {MAX_BYTES // 1024 // 1024}MB 上限")
    return raw, ctype


def _pdf_text(raw: bytes) -> tuple[str, str]:
    try:
        from pypdf import PdfReader
    except ImportError:
        return "", "未安装 pypdf，无法解析 PDF（pip install pypdf）"
    try:
        reader = PdfReader(io.BytesIO(raw))
        pages = [(p.extract_text() or "") for p in reader.pages]
    except Exception as exc:  # noqa: BLE001
        return "", f"PDF 解析失败：{type(exc).__name__}: {exc}"
    text = "\n".join(pages).strip()
    if len(text) < MIN_TEXT_CHARS:
        # 整页图片的扫描件没有文本层
        return "", "扫描件无文本层，需 OCR"
    return text, ""


def _docx_text(raw: bytes) -> tuple[str, str]:
    try:
        from docx import Document
    except ImportError:
        return "", "未安装 python-docx，无法解析 DOCX"
    try:
        d = Document(io.BytesIO(raw))
        parts = [p.text for p in d.paragraphs]
        for t in d.tables:
            for row in t.rows:
                parts.append("\t".join(c.text for c in row.cells))
    except Exception as exc:  # noqa: BLE001
        return "", f"DOCX 解析失败：{type(exc).__name__}: {exc}"
    text = "\n".join(parts).strip()
    if len(text) < MIN_TEXT_CHARS:
        return "", "DOCX 正文过短，可能只有图片"
    return text, ""


def _plain_text(raw: bytes) -> tuple[str, str]:
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            text = raw.decode(enc).strip()
        except (UnicodeDecodeError, LookupError):
            continue
        if len(text) >= MIN_TEXT_CHARS:
            return text, ""
        return "", f"附件文本过短（{len(text)} 字符）"
    return "", "无法解码附件文本"


def extract_from_bytes(raw: bytes, url: str) -> Attachment:
    """按扩展名/文件头选择抽取方式。"""
    low = url.lower().split("?")[0]
    kind = Path(low).suffix or ""
    if not kind and raw[:4] == b"%PDF":
        kind = ".pdf"

    if kind == ".pdf" or raw[:4] == b"%PDF":
        text, reason = _pdf_text(raw)
        kind = ".pdf"
    elif kind in (".docx", ".doc"):
        # 老式 .doc 是二进制复合文档，python-docx 处理不了，直接说明
        if kind == ".doc":
            text, reason = "", ".doc 旧格式不支持，请改用 .docx 或 PDF"
        else:
            text, reason = _docx_text(raw)
    else:
        text, reason = _plain_text(raw)

    return Attachment(url=url, text=text, ok=bool(text), reason=reason,
                      kind=kind, bytes=len(raw))


def try_attachments(html: str, base_url: str,
                    max_items: int = 3) -> AttachmentResult:
    """依次尝试页面里的附件，返回第一个抽到正文的。"""
    result = AttachmentResult()
    links = find_links(html, base_url)
    if not links:
        result.reason = "页面中未发现 PDF/DOCX 附件链接"
        return result

    for url in links[:max_items]:
        try:
            raw, _ctype = _download(url)
        except (urllib.error.URLError, ValueError, OSError) as exc:
            result.items.append(Attachment(url=url, ok=False,
                                           reason=f"下载失败：{exc}"))
            continue
        att = extract_from_bytes(raw, url)
        result.items.append(att)
        if att.ok and not result.best_text:
            result.best_text = att.text
            result.best_url = url
    if not result.best_text:
        reasons = "；".join(f"{Path(i.url).name}: {i.reason}"
                            for i in result.items if i.reason)
        result.reason = reasons or "附件均未抽到正文"
    return result


def extract_file(path: str | Path) -> Attachment:
    """本地附件抽取（离线/测试用）。"""
    p = Path(path)
    return extract_from_bytes(p.read_bytes(), str(p))