# -*- coding: utf-8 -*-
"""采集升级策略：直连 → 动态渲染 → 附件抽取。

问题（v0.3.0 背景）：
不少政务站点直接返回"渲染壳"：
- 广东省统计局公报页直连只有 ~2KB 导航文本，正文在 PDF 附件里（且是扫描件）
- 成都统计局对直连返回 HTTP 412，正文由前端脚本注入

本模块把"抓取"升级成一条有判据的链路：

    1. 直连抓取（web_fetch，零依赖）
    2. 判定有效字符数 / 是否含统计公报关键词
    3. 不够 → Ego Lite 动态渲染后再判定
    4. 仍不够 → 找 PDF/DOCX 附件，下载后抽文本
    5. 全都不行 → 返回失败并**逐个记录原因**

关键约束：
- 没有 Ego Lite、没有 pypdf 时必须优雅降级，不能抛错、不能让 CI 挂掉；
- 任何一个环节拿到的文本都必须交给 bulletin 解析器验证"真的可用"，
  而不是只看字符数——壳页面纯导航也能有 2KB。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from . import attachments as ATT
from . import bulletin as B
from . import research as R

# 有效正文阈值：低于此值认为"没拿到正文"
MIN_TEXT_CHARS = 1200
# 至少命中几个可解析指标才算"这篇是公报正文"
MIN_METRICS = 2


@dataclass
class Attempt:
    step: str
    ok: bool
    detail: str
    chars: int = 0
    metrics: int = 0
    backend: str = ""


@dataclass
class EscalationResult:
    ok: bool
    url: str
    text: str = ""
    final_url: str = ""
    backend: str = ""
    metrics: dict = field(default_factory=dict)
    attempts: list[Attempt] = field(default_factory=list)
    attachment_url: str = ""
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "url": self.url,
            "final_url": self.final_url,
            "backend": self.backend,
            "chars": len(self.text),
            "metrics": sorted(self.metrics),
            "attachment_url": self.attachment_url,
            "error": self.error,
            "attempts": [a.__dict__ for a in self.attempts],
        }


def assess_text(text: str) -> tuple[bool, int, dict]:
    """判断一段文本是否算"有效公报正文"。

    只看字符数不够：壳页面纯导航也能有两三千字。
    因此同时要求 bulletin 能抽出足够多的指标。
    """
    if not text:
        return False, 0, {}
    metrics = B.parse_metrics(text)
    raw = len(text.strip())
    good = raw >= MIN_TEXT_CHARS and len(metrics) >= MIN_METRICS
    return good, raw, metrics


def _ego_available() -> tuple[bool, str]:
    backend = R.get_backend("ego_lite")
    if backend is None:
        return False, "ego_lite 后端未注册"
    try:
        st = backend.probe()
    except Exception as exc:  # noqa: BLE001
        return False, f"ego 探测异常：{type(exc).__name__}: {exc}"
    return bool(st.available), st.reason


def fetch_with_escalation(url: str, *, timeout_ms: int = 45000,
                          allow_ego: bool = True,
                          allow_attachment: bool = True,
                          attempt_retries: int = 1) -> EscalationResult:
    """按「直连 → 渲染 → 附件」顺序抓取并验证正文。"""
    res = EscalationResult(ok=False, url=url)
    html_for_links = ""

    # ---------- 1) 直连 ----------
    direct = R.fetch(url, extract="text", preferred=["web_fetch"],
                     mode="basic", timeout_ms=timeout_ms,
                     max_retries=attempt_retries)
    good, chars, metrics = assess_text(direct.text)
    res.attempts.append(Attempt(
        step="direct", ok=good,
        detail=(f"backend={direct.backend} chars={chars} metrics={len(metrics)}"
                + ("" if good else f" err={direct.error or '正文不足'}")),
        chars=chars, metrics=len(metrics), backend=direct.backend))
    if direct.ok:
        html_for_links = _raw_html(url, timeout_ms)

    if good:
        res.ok, res.text, res.metrics = True, direct.text, metrics
        res.final_url, res.backend = direct.final_url or url, direct.backend
        return res

    # ---------- 2) Ego Lite 动态渲染 ----------
    if allow_ego:
        avail, why = _ego_available()
        if not avail:
            res.attempts.append(Attempt(step="ego_lite", ok=False,
                                        detail=f"跳过：{why}"))
        else:
            for wait in (1500, 5000):
                ego = R.fetch(url, extract="text", preferred=["ego_lite"],
                              timeout_ms=max(timeout_ms, 60000),
                              max_retries=1, backend_kwargs={"wait_ms": wait})
                good_e, chars_e, metrics_e = assess_text(ego.text)
                res.attempts.append(Attempt(
                    step=f"ego_lite(wait={wait})", ok=good_e,
                    detail=(f"chars={chars_e} metrics={len(metrics_e)}"
                            + ("" if good_e else f" err={ego.error or '正文不足'}")),
                    chars=chars_e, metrics=len(metrics_e), backend="ego_lite"))
                if not html_for_links and ego.ok:
                    html_for_links = _raw_html(url, timeout_ms)
                if good_e:
                    res.ok, res.text, res.metrics = True, ego.text, metrics_e
                    res.final_url, res.backend = ego.final_url or url, "ego_lite"
                    res.attempts[-1].detail += " → 采用渲染正文"
                    return res
    else:
        res.attempts.append(Attempt(step="ego_lite", ok=False,
                                    detail="跳过：调用方关闭"))

    # ---------- 3) 附件抽取 ----------
    if allow_attachment:
        if not html_for_links:
            html_for_links = _raw_html(url, timeout_ms)
        if not html_for_links:
            res.attempts.append(Attempt(step="attachment", ok=False,
                                        detail="跳过：取不到页面 HTML，无法定位附件"))
        else:
            att = ATT.try_attachments(html_for_links, url)
            good_a, chars_a, metrics_a = assess_text(att.best_text)
            res.attempts.append(Attempt(
                step="attachment", ok=good_a,
                detail=(f"附件 {att.best_url.split('/')[-1] if att.best_url else '无'}"
                        f" chars={chars_a} metrics={len(metrics_a)}"
                        + ("" if good_a else f" 原因：{att.reason}")),
                chars=chars_a, metrics=len(metrics_a), backend="attachment"))
            if good_a:
                res.ok, res.text, res.metrics = True, att.best_text, metrics_a
                res.final_url = att.best_url
                res.backend = "attachment"
                res.attachment_url = att.best_url
                return res

    reasons = [f"{a.step}:{a.detail}" for a in res.attempts if not a.ok]
    res.error = "未取得有效公报正文；" + "；".join(reasons[-4:])
    return res


def _raw_html(url: str, timeout_ms: int) -> str:
    """取原始 HTML 用于找附件链接（失败返回空串，不抛错）。"""
    try:
        import urllib.request

        req = urllib.request.Request(url, headers={
            "User-Agent": ATT.UA,
            "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
        })
        with urllib.request.urlopen(req, timeout=max(10, timeout_ms / 1000)) as resp:
            raw = resp.read(3 * 1024 * 1024)
            cs = resp.headers.get_content_charset() or "utf-8"
        for enc in (cs, "utf-8", "gb18030"):
            try:
                return raw.decode(enc)
            except (UnicodeDecodeError, LookupError):
                continue
        return raw.decode("utf-8", "replace")
    except Exception:  # noqa: BLE001 - 拿不到 HTML 只是少一条路，不阻断
        return ""