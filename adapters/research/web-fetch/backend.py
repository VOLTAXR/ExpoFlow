# -*- coding: utf-8 -*-
"""公开网页采集适配器说明与可选增强（Crawl4AI / Firecrawl）。

默认使用核心内置的 web_fetch（标准库，零依赖）。
如需 JS 渲染或结构化抽取，可自行安装以下任一工具，本适配器会检测到并启用：

- Crawl4AI（开源，Apache-2.0）：pip install crawl4ai
- Firecrawl（开源 + 托管服务，AGPL-3.0 / 付费托管）：pip install firecrawl-py

重要：本适配器不会自动安装任何候选项，也不会自动调用付费托管服务。
用户显式安装并配置后才启用。
"""
from __future__ import annotations

import shutil
from typing import Any

from expoflow import paths as P
from expoflow.research import Backend, BackendStatus, FetchResult, register


class Crawl4AiBackend(Backend):
    id = "crawl4ai"
    label = "Crawl4AI（开源，可选）"
    requires_network = True

    def probe(self) -> BackendStatus:
        try:
            import crawl4ai  # noqa: F401
        except ImportError:
            return BackendStatus(
                self.id, self.label, False,
                "未安装（可选，开源 Apache-2.0）。pip install crawl4ai 后启用。",
            )
        return BackendStatus(self.id, self.label, True, "crawl4ai 已安装")

    def fetch(self, url: str, *, extract: str = "text",
              timeout_ms: int = 45000, **kwargs: Any) -> FetchResult:
        try:
            from crawl4ai import AsyncWebCrawler
            import asyncio
        except ImportError as exc:
            return FetchResult(False, self.id, url, error=str(exc))

        async def _run() -> Any:
            async with AsyncWebCrawler(headless=True) as crawler:
                return await crawler.arun(url=url)

        try:
            result = asyncio.run(_run())
        except Exception as exc:  # noqa: BLE001
            return FetchResult(False, self.id, url,
                               error=f"{type(exc).__name__}: {exc}")
        md = getattr(getattr(result, "markdown", None), "raw_markdown", "") or ""
        return FetchResult(True, self.id, url, final_url=url,
                           title=url, text=md[:200000])


class FirecrawlBackend(Backend):
    id = "firecrawl"
    label = "Firecrawl（可选，需 API Key）"
    requires_network = True

    def probe(self) -> BackendStatus:
        import os
        try:
            import firecrawl  # noqa: F401
        except ImportError:
            return BackendStatus(
                self.id, self.label, False,
                "未安装（可选）。pip install firecrawl-py 并在 .env 配置 FIRECRAWL_API_KEY。",
            )
        if not os.environ.get("FIRECRAWL_API_KEY"):
            return BackendStatus(
                self.id, self.label, False,
                "已安装但缺少 FIRECRAWL_API_KEY；本流程不会自动调用付费服务。",
            )
        return BackendStatus(self.id, self.label, True, "已配置 API Key")

    def fetch(self, url: str, *, extract: str = "text",
              timeout_ms: int = 45000, **kwargs: Any) -> FetchResult:
        import os
        try:
            from firecrawl import FirecrawlApp
        except ImportError as exc:
            return FetchResult(False, self.id, url, error=str(exc))
        key = os.environ.get("FIRECRAWL_API_KEY")
        if not key:
            return FetchResult(False, self.id, url, error="缺少 FIRECRAWL_API_KEY")
        try:
            app = FirecrawlApp(api_key=key)
            res = app.scrape_url(url, formats=["markdown"])
            md = res.get("markdown") if isinstance(res, dict) else getattr(res, "markdown", "")
        except Exception as exc:  # noqa: BLE001
            return FetchResult(False, self.id, url,
                               error=f"{type(exc).__name__}: {exc}")
        return FetchResult(True, self.id, url, final_url=url,
                           title=url, text=(md or "")[:200000])


register(Crawl4AiBackend())
register(FirecrawlBackend())
