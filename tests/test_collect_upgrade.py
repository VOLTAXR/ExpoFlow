# -*- coding: utf-8 -*-
"""采集升级策略与附件抽取单元测试（v0.3.0）。

全部离线运行，不依赖网络、不依赖 Ego Lite、不依赖 pypdf：
用本地合成的 HTML/附件与打桩的 fetch 验证链路判定逻辑。

覆盖：
- 有效正文判定（壳页面字符多但无指标 → 判为无效）
- 直连够用时不触发升级
- 直连不足 → 尝试 Ego（可用/不可用两种）
- Ego 也不足 → 附件抽取
- 附件是扫描件/缺依赖 → 明确原因，不伪造文本
- 附件链接识别与去重
- 无 Ego Lite 时的优雅降级（CI 场景）
"""
from __future__ import annotations

import io
import json
from pathlib import Path

import _bootstrap  # noqa: F401
from expoflow import attachments as A
from expoflow import collect_strategy as CS
from expoflow import research as R

ROOT = _bootstrap.ROOT
RESULTS: list[dict] = []


def record(cid: str, name: str, ok: bool, detail: str) -> None:
    RESULTS.append({"id": cid, "name": name, "status": "pass" if ok else "fail",
                    "detail": detail})
    print(f"[{'PASS' if ok else 'FAIL'}] {cid} {name}")
    print(f"       {detail}")


# 一段"够用"的公报正文（指标齐全）
GOOD_TEXT = (
    "一、综合\n初步核算，全年实现地区生产总值12345.6亿元，比上年增长5.1%。\n"
    "年末常住人口1234.5万人。\n"
    "按常住人口计算，人均地区生产总值10.0万元。\n"
    "五、国内贸易\n全年社会消费品零售总额6789.0亿元。\n"
    "九、人民生活\n全年居民人均可支配收入56789元。\n"
) + "补充说明文字。" * 300

# 典型"渲染壳"：字符数够，但没有任何可解析指标
SHELL_TEXT = ("首页 机构概况 政务公开 统计数据 互动交流 政务服务 无障碍 长者版 "
              + "导航占位文字。" * 200)


def _stub_fetch(monkeypatch: dict):
    """把 research.fetch 换成按 preferred 返回预设结果的桩。"""
    def fake(url, *, extract="text", preferred=None, mode=None, timeout_ms=None,
             max_retries=None, extra_backend=None, backend_kwargs=None):
        key = (preferred or ["web_fetch"])[0]
        spec = monkeypatch.get(key, {})
        return R.FetchResult(
            ok=spec.get("ok", False), backend=key, url=url,
            text=spec.get("text", ""), final_url=url,
            error=spec.get("error"),
        )
    return fake


def with_stubs(specs: dict, fn):
    """临时打桩 research.fetch 与 ego 探测。"""
    orig_fetch = R.fetch
    orig_get = R.get_backend
    R.fetch = _stub_fetch(specs)
    R.get_backend = lambda bid: (
        _FakeBackend(specs.get("_ego_available", False)) if bid == "ego_lite" else orig_get(bid)
    )
    try:
        return fn()
    finally:
        R.fetch = orig_fetch
        R.get_backend = orig_get


class _FakeBackend:
    def __init__(self, available: bool):
        self._available = available

    def probe(self):
        return R.BackendStatus("ego_lite", "Ego Lite", self._available,
                               "可用" if self._available else "未安装（测试桩）")


# ---------------------------------------------------------------- S01 判定逻辑

def s01_assess() -> None:
    ok_good, chars_good, m_good = CS.assess_text(GOOD_TEXT)
    ok_shell, chars_shell, m_shell = CS.assess_text(SHELL_TEXT)
    ok_none, _, _ = CS.assess_text("")
    ok = (ok_good and not ok_shell and not ok_none
          and chars_shell > CS.MIN_TEXT_CHARS and len(m_shell) == 0)
    record("S01", "有效正文判定（壳页面不算）", ok,
           f"正文 chars={chars_good} metrics={len(m_good)} → {ok_good}；"
           f"壳 chars={chars_shell} metrics={len(m_shell)} → {ok_shell}（应为 False）")


# ---------------------------------------------------------------- S02 直连够用

def s02_direct_enough() -> None:
    def run():
        return CS.fetch_with_escalation("http://x/good", allow_attachment=False)
    res = with_stubs({"web_fetch": {"ok": True, "text": GOOD_TEXT}}, run)
    steps = [a.step for a in res.attempts]
    ok = res.ok and res.backend == "web_fetch" and steps == ["direct"]
    record("S02", "直连正文够用时不升级", ok,
           f"ok={res.ok} backend={res.backend} steps={steps}")


# ---------------------------------------------------------------- S03 壳 → Ego

def s03_shell_to_ego() -> None:
    def run():
        return CS.fetch_with_escalation("http://x/shell", allow_attachment=False)
    res = with_stubs({
        "web_fetch": {"ok": True, "text": SHELL_TEXT},
        "ego_lite": {"ok": True, "text": GOOD_TEXT},
        "_ego_available": True,
    }, run)
    steps = [a.step for a in res.attempts]
    ok = (res.ok and res.backend == "ego_lite"
          and any(s.startswith("ego_lite") for s in steps))
    record("S03", "壳页面自动升级到 Ego 渲染", ok,
           f"ok={res.ok} backend={res.backend} steps={steps}")


# ---------------------------------------------------------------- S04 无 Ego 降级

def s04_no_ego_degrades() -> None:
    def run():
        return CS.fetch_with_escalation("http://x/shell2", allow_attachment=False)
    res = with_stubs({
        "web_fetch": {"ok": True, "text": SHELL_TEXT},
        "_ego_available": False,
    }, run)
    ego_attempt = next((a for a in res.attempts if a.step == "ego_lite"), None)
    ok = (not res.ok and ego_attempt is not None and not ego_attempt.ok
          and "跳过" in ego_attempt.detail and bool(res.error))
    record("S04", "无 Ego Lite 时优雅降级（不抛错）", ok,
           f"ok={res.ok} ego_detail={ego_attempt.detail if ego_attempt else None}")


# ---------------------------------------------------------------- S05 附件链接识别

def s05_find_links() -> None:
    html = """
    <a href="/files/a.pdf">公报PDF</a>
    <a href='sub/b.DOCX'>附件B</a>
    <a href="/files/a.pdf">重复</a>
    <a href="/news/1.html">普通链接</a>
    <img src="/img/c.png">
    <a href="/files/d.doc">旧格式</a>
    """
    links = A.find_links(html, "http://site.gov.cn/tjgb/post.html")
    ok = (len(links) == 3
          and links[0] == "http://site.gov.cn/files/a.pdf"
          and any(l.endswith("b.DOCX") for l in links)
          and any(l.endswith("d.doc") for l in links)
          and not any(l.endswith((".html", ".png")) for l in links))
    record("S05", "附件链接识别与去重", ok, f"{len(links)} 个：{links}")


# ---------------------------------------------------------------- S06 附件抽取

def s06_attachment_extract() -> None:
    """TXT 附件可抽取；扫描件 PDF 必须给出 '需 OCR' 而不是编文本。"""
    import tempfile

    ok_txt = False
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False,
                                     encoding="utf-8") as fh:
        fh.write(GOOD_TEXT)
        txt_path = fh.name
    try:
        att = A.extract_file(txt_path)
        ok_txt = att.ok and len(att.text) > CS.MIN_TEXT_CHARS
    finally:
        Path(txt_path).unlink(missing_ok=True)

    # 一个只有极短文本层的 PDF：构造最简 PDF 较复杂，改为直接验证判定函数
    # 对"抽不出文本"的处理路径
    att_empty = A.extract_from_bytes(b"%PDF-1.4\n%fake\n", "http://x/fake.pdf")
    scanned_handled = (not att_empty.ok and
                       ("需 OCR" in att_empty.reason or "失败" in att_empty.reason
                        or "pypdf" in att_empty.reason))
    ok = ok_txt and scanned_handled
    record("S06", "附件抽取与扫描件识别", ok,
           f"TXT ok={ok_txt}；伪 PDF 原因={att_empty.reason}")


# ---------------------------------------------------------------- S07 壳 → 附件

def s07_shell_to_attachment() -> None:
    """直连与 Ego 都不行时，附件路径要被执行并记录原因。"""
    def run():
        return CS.fetch_with_escalation("http://x/att", allow_ego=False,
                                        allow_attachment=True)
    res = with_stubs({"web_fetch": {"ok": True, "text": SHELL_TEXT}}, run)
    att = next((a for a in res.attempts if a.step == "attachment"), None)
    # 该 URL 无真实附件，允许"未发现附件"或"下载失败"，但必须记录且不抛错
    ok = (not res.ok and att is not None and not att.ok and bool(att.detail))
    record("S07", "壳页面触发附件路径并记录原因", ok,
           f"attachment_detail={att.detail if att else None}")


# ---------------------------------------------------------------- S08 结果可序列化

def s08_serializable() -> None:
    def run():
        return CS.fetch_with_escalation("http://x/ser", allow_attachment=False)
    res = with_stubs({"web_fetch": {"ok": True, "text": GOOD_TEXT}}, run)
    d = res.to_dict()
    ok = json.dumps(d, ensure_ascii=False) and "attempts" in d and "metrics" in d
    record("S08", "升级结果可 JSON 序列化", bool(ok),
           f"keys={sorted(d)}")


CASES = [s01_assess, s02_direct_enough, s03_shell_to_ego, s04_no_ego_degrades,
         s05_find_links, s06_attachment_extract, s07_shell_to_attachment,
         s08_serializable]


def main() -> int:
    print("ExpoFlow 采集升级策略测试")
    print("=" * 70)
    for fn in CASES:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            import traceback
            record(fn.__name__, fn.__name__, False,
                   f"{type(exc).__name__}: {exc}\n{traceback.format_exc()[-400:]}")
    passed = sum(1 for r in RESULTS if r["status"] == "pass")
    failed = len(RESULTS) - passed
    print("=" * 70)
    print(f"通过 {passed} / 失败 {failed}（共 {len(RESULTS)}）")
    out = ROOT / "tests" / "results_collect.json"
    out.write_text(json.dumps({"passed": passed, "failed": failed,
                               "results": RESULTS}, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"写入 {out}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())