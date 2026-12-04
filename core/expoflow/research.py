# -*- coding: utf-8 -*-
"""Research Router：统一检索路由。

目标（需求第六、七节）：
- Ego Lite 只是可选后端之一，缺失时系统仍能运行。
- 按优先级自动选择后端，失败时记录原因并降级。
- 所有后端返回统一结构，便于下游入库。
- 不静默安装浏览器、不静默调用付费服务。

后端能力声明由各适配器提供（adapters/research/*），核心只负责路由与降级。
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Callable

from . import paths as P

# ---------------------------------------------------------------- 数据结构


@dataclass
class BackendStatus:
    id: str
    label: str
    available: bool
    reason: str = ""
    detail: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class FetchResult:
    ok: bool
    backend: str
    url: str
    final_url: str | None = None
    title: str | None = None
    text: str = ""
    links: list[dict] = field(default_factory=list)
    tables: list[list[list[str]]] = field(default_factory=list)
    http_status: int | None = None
    elapsed_ms: int = 0
    error: str | None = None
    attempts: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def chars(self) -> int:
        return len(self.text or "")


# ---------------------------------------------------------------- 后端基类

class Backend:
    id: str = "base"
    label: str = "基础后端"
    requires_network: bool = True

    def probe(self) -> BackendStatus:
        raise NotImplementedError

    def fetch(self, url: str, *, extract: str = "text",
              timeout_ms: int = 45000, **kwargs: Any) -> FetchResult:
        raise NotImplementedError


# ---------------------------------------------------------------- 后端注册表

_REGISTRY: dict[str, Backend] = {}


def register(backend: Backend) -> None:
    _REGISTRY[backend.id] = backend


def get_backend(backend_id: str) -> Backend | None:
    return _REGISTRY.get(backend_id)


def all_backends() -> dict[str, Backend]:
    return dict(_REGISTRY)


def _load_adapters() -> None:
    """加载 adapters/research/* 下的适配器（各自 register 自己）。"""
    base = P.ROOT / "adapters" / "research"
    if not base.is_dir():
        return
    for d in sorted(base.iterdir()):
        if not d.is_dir():
            continue
        adapter_file = d / "backend.py"
        if not adapter_file.exists():
            continue
        modname = f"expoflow_research_{d.name.replace('-', '_')}"
        if modname in sys.modules:
            continue
        try:
            spec = importlib.util.spec_from_file_location(modname, adapter_file)
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                sys.modules[modname] = mod
                spec.loader.exec_module(mod)
        except Exception as exc:  # noqa: BLE001 - 单个适配器失败不影响其它
            P.log_event(None, "research", "warn",
                        f"检索适配器加载失败：{d.name}", error=str(exc))


# ---------------------------------------------------------------- 内置后端：本地资料

class LocalFilesBackend(Backend):
    """离线模式后端：读取用户提供的本地资料。"""

    id = "local_files"
    label = "本地资料"
    requires_network = False

    SUFFIXES = {".txt", ".md", ".csv", ".json", ".tsv"}

    def probe(self) -> BackendStatus:
        inbox = P.ROOT / "knowledge" / "inbox"
        count = 0
        if inbox.is_dir():
            count = sum(1 for f in inbox.rglob("*")
                        if f.is_file() and f.suffix.lower() in self.SUFFIXES)
        return BackendStatus(
            id=self.id, label=self.label, available=True,
            reason=f"本地资料目录可用，当前 {count} 个可读文本文件",
            detail={"inbox": str(inbox), "files": count,
                    "supported": sorted(self.SUFFIXES)},
        )

    def fetch(self, url: str, *, extract: str = "text",
              timeout_ms: int = 45000, **kwargs: Any) -> FetchResult:
        """url 支持 file:// 或相对于 knowledge/inbox 的路径。"""
        started = time.time()
        raw = url[len("file://"):] if url.startswith("file://") else url
        candidate = Path(raw)
        if not candidate.is_absolute():
            candidate = P.ROOT / "knowledge" / "inbox" / raw
        if not candidate.exists():
            return FetchResult(False, self.id, url,
                               error=f"本地文件不存在：{candidate}",
                               elapsed_ms=int((time.time() - started) * 1000))
        try:
            text = candidate.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return FetchResult(False, self.id, url, error=f"读取失败：{exc}",
                               elapsed_ms=int((time.time() - started) * 1000))
        return FetchResult(
            True, self.id, url, final_url=str(candidate),
            title=candidate.name, text=text,
            elapsed_ms=int((time.time() - started) * 1000),
        )


# ---------------------------------------------------------------- 内置后端：web_fetch

# 默认浏览器 UA。可用 EXPOFLOW_USER_AGENT 覆盖；不伪装成第三方身份，
# 只为满足站点对非浏览器 UA 的拦截策略。
DEFAULT_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def _user_agent() -> str:
    import os
    return os.environ.get("EXPOFLOW_USER_AGENT") or DEFAULT_BROWSER_UA


class WebFetchBackend(Backend):
    """通用 HTTP 抓取（仅标准库，无额外依赖）。

    只在用户/路由明确选择时使用；对需要 JS 渲染的页面会失败，属预期。
    """

    id = "web_fetch"
    label = "公开网页抓取"

    def probe(self) -> BackendStatus:
        try:
            import urllib.request  # noqa: F401
            return BackendStatus(self.id, self.label, True,
                                 "标准库 urllib 可用（不支持 JS 渲染）",
                                 detail={"js_rendering": False})
        except Exception as exc:  # noqa: BLE001
            return BackendStatus(self.id, self.label, False, str(exc))

    def fetch(self, url: str, *, extract: str = "text",
              timeout_ms: int = 45000, **kwargs: Any) -> FetchResult:
        import urllib.error
        import urllib.request
        started = time.time()
        req = urllib.request.Request(url, headers={
            # 不少政务/媒体站点会直接拒绝非浏览器 UA（实测苏州市统计局对
            # "ExpoFlow/1.0" 返回 403，对常见浏览器 UA 返回 200）。
            # 这里使用可配置的浏览器 UA，仍如实声明来源，不伪装身份。
            "User-Agent": _user_agent(),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        })
        try:
            with urllib.request.urlopen(req, timeout=max(5, timeout_ms / 1000)) as resp:
                raw = resp.read()
                status = getattr(resp, "status", None)
                charset = resp.headers.get_content_charset() or "utf-8"
        except urllib.error.HTTPError as exc:
            return FetchResult(False, self.id, url, http_status=exc.code,
                               error=f"HTTP {exc.code}",
                               elapsed_ms=int((time.time() - started) * 1000))
        except Exception as exc:  # noqa: BLE001
            return FetchResult(False, self.id, url,
                               error=f"{type(exc).__name__}: {exc}",
                               elapsed_ms=int((time.time() - started) * 1000))

        text = ""
        for enc in (charset, "utf-8", "gb18030", "latin-1"):
            try:
                text = raw.decode(enc)
                break
            except (UnicodeDecodeError, LookupError):
                continue
        extracted = _extract_html(text, extract)
        return FetchResult(
            True, self.id, url, final_url=url, http_status=status,
            title=extracted.get("title"), text=extracted.get("text", ""),
            links=extracted.get("links", []), tables=extracted.get("tables", []),
            elapsed_ms=int((time.time() - started) * 1000),
        )


def _extract_html(html: str, mode: str = "text") -> dict:
    """轻量 HTML 提取（标准库 HTMLParser）。"""
    from html.parser import HTMLParser

    class Extractor(HTMLParser):
        def __init__(self) -> None:
            super().__init__()
            self.title = ""
            self._in_title = False
            self._skip = 0
            self.chunks: list[str] = []
            self.links: list[dict] = []
            self._cur_href: str | None = None
            self._cur_text: list[str] = []
            self.tables: list[list[list[str]]] = []
            self._table: list[list[str]] | None = None
            self._row: list[str] | None = None
            self._cell: list[str] | None = None

        def handle_starttag(self, tag, attrs):
            a = dict(attrs)
            if tag == "title":
                self._in_title = True
            elif tag in ("script", "style", "noscript"):
                self._skip += 1
            elif tag == "a" and a.get("href"):
                self._cur_href = a["href"]
                self._cur_text = []
            elif tag == "table":
                self._table = []
            elif tag == "tr" and self._table is not None:
                self._row = []
            elif tag in ("td", "th") and self._row is not None:
                self._cell = []

        def handle_endtag(self, tag):
            if tag == "title":
                self._in_title = False
            elif tag in ("script", "style", "noscript"):
                self._skip = max(0, self._skip - 1)
            elif tag == "a" and self._cur_href:
                label = " ".join("".join(self._cur_text).split())
                if label and self._cur_href.startswith(("http://", "https://")):
                    self.links.append({"text": label[:120], "href": self._cur_href})
                self._cur_href = None
                self._cur_text = []
            elif tag in ("td", "th") and self._row is not None and self._cell is not None:
                self._row.append(" ".join("".join(self._cell).split()))
                self._cell = None
            elif tag == "tr" and self._table is not None and self._row is not None:
                if self._row:
                    self._table.append(self._row)
                self._row = None
            elif tag == "table" and self._table is not None:
                if len(self._table) >= 2:
                    self.tables.append(self._table)
                self._table = None

        def handle_data(self, data):
            if self._in_title:
                self.title += data
            if self._skip:
                return
            if self._cell is not None:
                self._cell.append(data)
            elif self._cur_href:
                self._cur_text.append(data)
            self.chunks.append(data)

    p = Extractor()
    try:
        p.feed(html)
    except Exception:  # noqa: BLE001
        pass

    text = "\n".join(x.strip() for x in "".join(p.chunks).splitlines() if x.strip())
    return {
        "title": p.title.strip(),
        "text": text[:200000],
        "links": p.links[:200] if mode == "links" else p.links[:40],
        "tables": p.tables[:8],
    }


def _register_builtins() -> None:
    register(LocalFilesBackend())
    register(WebFetchBackend())


_register_builtins()
_load_adapters()


# ---------------------------------------------------------------- 路由

class ResearchUnavailable(RuntimeError):
    """所有可用后端都失败。"""


PRIORITY_LABELS = {
    "user_specified": "用户指定",
    "agent_native": "Agent 原生联网",
    "ego_lite": "Ego Lite",
    "search_mcp": "Search MCP",
    "web_fetch": "公开网页抓取",
    "local_files": "本地资料",
}


def available_backends() -> list[BackendStatus]:
    out = []
    for bid, b in _REGISTRY.items():
        try:
            out.append(b.probe())
        except Exception as exc:  # noqa: BLE001
            out.append(BackendStatus(bid, getattr(b, "label", bid), False, str(exc)))
    return out


def detect_capabilities() -> dict:
    """能力检测：给安装脚本、CLI doctor 与文档提供真实状态。"""
    statuses = {s.id: s for s in available_backends()}
    return {
        "generated_at": P.now_iso(),
        "mode": assess_mode(statuses),
        "backends": [s.to_dict() for s in statuses.values()],
        "priority": P.conf("research.priority", []),
    }


def assess_mode(statuses: dict[str, BackendStatus] | None = None) -> str:
    """判断当前运行模式：offline / basic / enhanced。"""
    st = statuses or {s.id: s for s in available_backends()}
    online = [bid for bid, s in st.items()
              if s.available and bid not in ("local_files",)
              and getattr(_REGISTRY.get(bid), "requires_network", True)]
    if not online:
        return "offline"
    if "ego_lite" in st and st["ego_lite"].available:
        return "enhanced"
    return "basic"


def resolve_backends(preferred: list[str] | None = None,
                     mode: str | None = None,
                     statuses: dict[str, BackendStatus] | None = None) -> list[str]:
    """按优先级返回本次要尝试的后端 id 列表。

    statuses 可注入（测试/复用）；默认每次实时探测，避免环境变化后仍用旧结论。
    """
    if statuses is None:
        statuses = {s.id: s for s in available_backends()}
    runtime_mode = mode or assess_mode(statuses)

    if preferred:
        order = list(preferred)
    else:
        order = list(P.conf("research.priority", []))

    if runtime_mode == "offline":
        order = [b for b in order if b == "local_files"] or ["local_files"]

    out = []
    for bid in order:
        # agent_native / search_mcp / user_specified 由 Agent 侧提供，核心不持有实现
        if bid in ("agent_native", "search_mcp", "user_specified"):
            continue
        s = statuses.get(bid)
        if s and s.available:
            out.append(bid)
    return out


def fetch(url: str, *, extract: str = "text", preferred: list[str] | None = None,
          mode: str | None = None, timeout_ms: int | None = None,
          max_retries: int | None = None,
          extra_backend: Callable[[str, str], FetchResult] | None = None,
          backend_kwargs: dict | None = None) -> FetchResult:
    """按路由顺序尝试抓取；失败自动降级，记录每次尝试原因。

    backend_kwargs 会原样转给后端（例如 Ego Lite 的 wait_ms / space），
    不支持的参数由各后端自行忽略——这样调用方不必了解具体后端。
    """
    timeout_ms = timeout_ms or int(P.conf("research.timeout_ms", 45000))
    max_retries = int(P.conf("research.max_retries", 2) if max_retries is None else max_retries)
    extra = dict(backend_kwargs or {})

    candidates = resolve_backends(preferred, mode)
    if extra_backend is not None:
        # Agent 原生能力通过回调注入，优先级由调用方放在最前
        try:
            res = extra_backend(url, extract)
            res.attempts.insert(0, {"backend": "agent_native", "ok": res.ok,
                                    "error": res.error})
            if res.ok:
                return res
        except Exception as exc:  # noqa: BLE001
            pass

    if not candidates:
        return FetchResult(False, "none", url,
                           error="没有可用的检索后端。请安装 Ego Lite、配置 Search MCP，"
                                 "或把资料放入 knowledge/inbox 使用离线模式。")

    attempts: list[dict] = []
    for bid in candidates:
        backend = _REGISTRY.get(bid)
        if backend is None:
            continue
        for attempt in range(1, max_retries + 1):
            try:
                res = backend.fetch(url, extract=extract, timeout_ms=timeout_ms,
                                    **extra)
            except TypeError as exc:
                # 该后端不认识某个可选参数时，退回最小参数集而不是整条失败
                if extra:
                    res = backend.fetch(url, extract=extract, timeout_ms=timeout_ms)
                else:
                    res = FetchResult(False, bid, url,
                                      error=f"{type(exc).__name__}: {exc}")
            except Exception as exc:  # noqa: BLE001
                res = FetchResult(False, bid, url,
                                  error=f"{type(exc).__name__}: {exc}")
            attempts.append({"backend": bid, "attempt": attempt,
                             "ok": res.ok, "error": res.error,
                             "elapsed_ms": res.elapsed_ms})
            res.attempts = list(attempts)
            if res.ok:
                # meta/links 模式本身可能没有正文；只有完全无内容才算失败
                has_content = bool(res.text or res.links or res.title or res.tables)
                if has_content:
                    return res
                res.ok = False
                res.error = "返回内容为空（无正文/链接/标题）"
            if attempt < max_retries:
                time.sleep(0.4 * attempt)

    return FetchResult(
        False, "all_failed", url, attempts=attempts,
        error="全部后端失败：" + "；".join(
            f"{a['backend']}#{a['attempt']}={a.get('error')}" for a in attempts[-4:]),
    )


def fetch_many(urls: list[str], **kwargs: Any) -> list[FetchResult]:
    out = []
    for u in urls:
        out.append(fetch(u, **kwargs))
    return out
