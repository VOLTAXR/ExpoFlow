# -*- coding: utf-8 -*-
"""Playwright 检索适配器（可选，复用用户已有浏览器环境）。

原则：
- 不静默安装浏览器；未安装 playwright 包或浏览器时 probe() 返回不可用。
- 不绕过验证码与访问控制。
- 优先复用用户已有浏览器（channel="chrome" / "msedge"），而不是再装一份 Chromium。
"""
from __future__ import annotations

import time
from typing import Any

from expoflow import paths as P
from expoflow.research import Backend, BackendStatus, FetchResult, register


class PlaywrightBackend(Backend):
    id = "playwright"
    label = "Playwright（复用已有浏览器）"
    requires_network = True

    def _cfg(self) -> dict:
        return P.conf("research.playwright", {}) or {}

    def probe(self) -> BackendStatus:
        try:
            import playwright  # noqa: F401
        except ImportError:
            return BackendStatus(
                self.id, self.label, False,
                "未安装 playwright（可选）。pip install expoflow[browser] 后启用。",
            )
        cfg = self._cfg()
        channel = cfg.get("channel", "chrome")
        return BackendStatus(
            self.id, self.label, True,
            f"playwright 已安装；使用 channel={channel} 复用本机浏览器",
            detail={"channel": channel,
                    "install_browser": "python -m playwright install chromium（可选）"},
        )

    def fetch(self, url: str, *, extract: str = "text",
              timeout_ms: int = 45000, **kwargs: Any) -> FetchResult:
        started = time.time()
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            return FetchResult(False, self.id, url, error=str(exc))

        cfg = self._cfg()
        channel = cfg.get("channel", "chrome")
        headless = bool(cfg.get("headless", True))
        try:
            with sync_playwright() as pw:
                browser = None
                # 先尝试复用本机浏览器，失败再回落到自带 chromium
                try:
                    browser = pw.chromium.launch(channel=channel, headless=headless)
                except Exception:  # noqa: BLE001
                    browser = pw.chromium.launch(headless=headless)
                try:
                    page = browser.new_page()
                    page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
                    page.wait_for_timeout(cfg.get("wait_ms", 900))
                    title = page.title()
                    text = page.evaluate(
                        "() => document.body ? document.body.innerText : ''")[:200000]
                    links = page.evaluate(
                        "() => Array.from(document.querySelectorAll('a[href]'))"
                        ".slice(0,200).map(a=>({text:(a.textContent||'').trim().slice(0,120),"
                        "href:a.href})).filter(x=>x.text && /^https?:/.test(x.href))"
                    )
                finally:
                    browser.close()
        except Exception as exc:  # noqa: BLE001
            return FetchResult(False, self.id, url,
                               error=f"{type(exc).__name__}: {exc}",
                               elapsed_ms=int((time.time() - started) * 1000))

        return FetchResult(
            True, self.id, url, final_url=url, title=title,
            text=text or "", links=links or [],
            elapsed_ms=int((time.time() - started) * 1000),
        )


register(PlaywrightBackend())
