# -*- coding: utf-8 -*-
"""Ego Lite 检索适配器（可选后端）。

Ego Lite 是可选增强工具，不是必需依赖：
- 未安装时 probe() 返回 available=False，路由自动跳过。
- 已安装时提供真实浏览器渲染能力（JS 页面、登录态）。

真实接口（ego-browser skill v2.2.1，本机实测 0.6.4.28）：
  ego-browser nodejs -e "await import('file:///.../runner.mjs')"
  taskSpace(name) -> TaskSpace; task.page("p1") -> Page
  page.goto(url, {timeout}) / page.evaluate(fn) / task.finish({keep: []})

实测约束：
- `ego-browser nodejs` 不转发额外 argv，也不继承调用方环境变量，
  因此 runner 与 task.json 必须放在同一临时目录，由 runner 自读同级 task.json。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from expoflow import paths as P
from expoflow.research import Backend, BackendStatus, FetchResult, register

MARK_BEGIN = "<<<EGO_JSON>>>"
MARK_END = "<<<END_EGO_JSON>>>"

RUNNER_NAME = "ego_runner.mjs"
RUNNER_SRC = Path(__file__).resolve().parent / RUNNER_NAME

# 常见安装位置（跨平台）
_CANDIDATES = [
    "ego-browser",
    os.path.expanduser("~/.local/share/ego/active_version_dir/ego-browser"),
    os.path.expanduser("~/.local/share/ego/active_version_dir/ego-browser.exe"),
    "/Applications/ego lite.app/Contents/MacOS/ego-browser",
    "/usr/local/bin/ego-browser",
    r"C:\Users\%USERNAME%\.local\share\ego\active_version_dir\ego-browser.exe",
]


def _resolve_cli() -> str | None:
    found = shutil.which("ego-browser")
    if found:
        return found
    for cand in _CANDIDATES:
        expanded = os.path.expandvars(os.path.expanduser(cand))
        if Path(expanded).exists():
            return expanded
    return None


def _decode(raw: bytes) -> str:
    for enc in ("utf-8", "gbk", "cp936", "latin-1"):
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")


def _extract_mark(text: str) -> dict | None:
    i = text.find(MARK_BEGIN)
    j = text.find(MARK_END)
    if i < 0 or j < 0 or j < i:
        return None
    blob = text[i + len(MARK_BEGIN):j].strip()
    try:
        return json.loads(blob)
    except json.JSONDecodeError:
        s, e = blob.find("{"), blob.rfind("}")
        if s >= 0 and e > s:
            try:
                return json.loads(blob[s:e + 1])
            except json.JSONDecodeError:
                return None
    return None


class EgoLiteBackend(Backend):
    id = "ego_lite"
    label = "Ego Lite（浏览器渲染）"
    requires_network = True

    def __init__(self) -> None:
        self._cli: str | None = None

    # -------------------------------------------------- 探测

    def probe(self) -> BackendStatus:
        cli = _resolve_cli()
        if not cli:
            return BackendStatus(
                self.id, self.label, False,
                "未安装 Ego Lite（可选）。安装后自动启用；当前可改用 Agent 原生搜索或本地资料。",
            )
        version = "unknown"
        try:
            proc = subprocess.run([cli, "--version"], capture_output=True, timeout=60)
            version = _decode(proc.stdout or proc.stderr).strip().splitlines()[0]
        except Exception as exc:  # noqa: BLE001
            return BackendStatus(self.id, self.label, False,
                                 f"ego-browser 存在但无法执行：{exc}")
        self._cli = cli
        return BackendStatus(
            self.id, self.label, True, f"{version}",
            detail={"cli": cli, "version": version,
                    "js_rendering": True, "login_session": True},
        )

    # -------------------------------------------------- 抓取

    def fetch(self, url: str, *, extract: str = "text",
              timeout_ms: int = 45000, space: str | None = None,
              wait_ms: int = 900, **kwargs) -> FetchResult:
        cli = self._cli or _resolve_cli()
        if not cli:
            return FetchResult(False, self.id, url, error="Ego Lite 不可用")
        if not RUNNER_SRC.exists():
            return FetchResult(False, self.id, url,
                               error=f"runner 脚本缺失：{RUNNER_SRC}")

        import time
        started = time.time()
        job = {
            "space": space or "expoflow-research",
            "timeoutMs": timeout_ms,
            "jobs": [{"id": "one", "url": url, "extract": extract, "waitMs": wait_ms}],
        }
        logs_dir = P.ROOT / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)
        tmpdir = Path(tempfile.mkdtemp(prefix="ego-", dir=str(logs_dir)))
        try:
            runner = tmpdir / RUNNER_NAME
            shutil.copyfile(RUNNER_SRC, runner)
            (tmpdir / "task.json").write_text(
                json.dumps(job, ensure_ascii=False), encoding="utf-8")
            url_expr = "file:///" + runner.as_posix().lstrip("/")
            proc = subprocess.run(
                [cli, "nodejs", "-e", f"await import('{url_expr}')"],
                capture_output=True, timeout=max(60, timeout_ms / 1000 * 2 + 30),
            )
        except subprocess.TimeoutExpired:
            return FetchResult(False, self.id, url, error="ego-browser 执行超时",
                               elapsed_ms=int((time.time() - started) * 1000))
        except Exception as exc:  # noqa: BLE001
            return FetchResult(False, self.id, url,
                               error=f"{type(exc).__name__}: {exc}",
                               elapsed_ms=int((time.time() - started) * 1000))
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

        combined = _decode(proc.stdout or b"") + "\n" + _decode(proc.stderr or b"")
        parsed = _extract_mark(combined)
        if parsed is None:
            return FetchResult(
                False, self.id, url,
                error="未找到结果标记块（ego-browser 启动或渲染失败）",
                elapsed_ms=int((time.time() - started) * 1000),
            )
        if not parsed.get("ok"):
            return FetchResult(False, self.id, url,
                               error=str(parsed.get("error"))[:500],
                               elapsed_ms=int((time.time() - started) * 1000))

        items = parsed.get("results") or []
        if not items:
            return FetchResult(False, self.id, url, error="无返回结果",
                               elapsed_ms=int((time.time() - started) * 1000))
        item = items[0]
        if not item.get("ok"):
            return FetchResult(False, self.id, item.get("finalUrl") or url,
                               error=str(item.get("error"))[:500],
                               elapsed_ms=item.get("elapsedMs", 0))

        data = item.get("data") or {}
        return FetchResult(
            True, self.id, url,
            final_url=item.get("finalUrl") or url,
            title=data.get("title"),
            text=str(data.get("text") or ""),
            links=data.get("links") or [],
            tables=data.get("tables") or [],
            http_status=item.get("httpStatus"),
            elapsed_ms=item.get("elapsedMs", 0),
        )


register(EgoLiteBackend())
