# -*- coding: utf-8 -*-
"""Search MCP 适配器（可选后端）。

设计：不内置任何付费搜索 API。用户配置自己的 MCP 搜索服务后，
把该服务的检索结果按统一结构交给核心。

配置方式（config/expoflow.yaml）：
  research:
    search_mcp:
      enabled: true
      command: ["npx", "-y", "@your/search-mcp"]
      env: {}
      tool: "search"          # 可选，MCP 工具名
      timeout_seconds: 60

若未配置，probe() 返回不可用，路由自动跳过——不报错、不阻塞。
"""
from __future__ import annotations

import json
import subprocess
from typing import Any

from expoflow import paths as P
from expoflow.research import Backend, BackendStatus, FetchResult, register


class SearchMcpBackend(Backend):
    id = "search_mcp"
    label = "Search MCP（用户配置）"
    requires_network = True

    def _cfg(self) -> dict:
        return P.conf("research.search_mcp", {}) or {}

    def probe(self) -> BackendStatus:
        cfg = self._cfg()
        if not cfg.get("enabled"):
            return BackendStatus(
                self.id, self.label, False,
                "未启用。在 config/expoflow.yaml 的 research.search_mcp 中配置后启用"
                "（不强制付费 API）。",
            )
        cmd = cfg.get("command")
        if not cmd:
            return BackendStatus(self.id, self.label, False, "缺少 command 配置")
        exe = cmd[0] if isinstance(cmd, list) else str(cmd)
        import shutil
        if not shutil.which(exe):
            return BackendStatus(self.id, self.label, False,
                                 f"命令不可执行：{exe}")
        return BackendStatus(
            self.id, self.label, True, f"已配置：{' '.join(cmd) if isinstance(cmd, list) else cmd}",
            detail={"tool": cfg.get("tool"), "protocol": "stdio"},
        )

    def fetch(self, url: str, *, extract: str = "text",
              timeout_ms: int = 45000, **kwargs: Any) -> FetchResult:
        """MCP 后端通常按 query 搜索而非按 URL 抓取。

        这里约定：url 形如 "mcp://search?q=<关键词>" 时执行搜索；
        其它形式返回不支持，交由下游后端处理。
        """
        if not url.startswith("mcp://"):
            return FetchResult(False, self.id, url,
                               error="Search MCP 只在 mcp://search?q=... 形式下启用；"
                                     "普通 URL 交给网页抓取后端")
        cfg = self._cfg()
        if not cfg.get("enabled"):
            return FetchResult(False, self.id, url, error="未启用 Search MCP")
        cmd = cfg.get("command")
        if not cmd:
            return FetchResult(False, self.id, url, error="缺少 command 配置")

        if isinstance(cmd, str):
            cmd = [cmd]
        query = url.split("q=", 1)[-1] if "q=" in url else url
        payload = {
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": cfg.get("tool", "search"), "arguments": {"query": query}},
        }
        try:
            proc = subprocess.run(
                cmd, input=json.dumps(payload),
                capture_output=True, text=True,
                timeout=cfg.get("timeout_seconds", 60),
                env={**__import__("os").environ, **(cfg.get("env") or {})},
            )
        except Exception as exc:  # noqa: BLE001
            return FetchResult(False, self.id, url,
                               error=f"MCP 调用失败：{type(exc).__name__}: {exc}")
        if proc.returncode != 0:
            return FetchResult(False, self.id, url,
                               error=f"MCP 退出码 {proc.returncode}: {(proc.stderr or '')[:300]}")
        return FetchResult(True, self.id, url, final_url=url,
                           title=f"Search MCP: {query}",
                           text=(proc.stdout or "")[:200000])


register(SearchMcpBackend())
