# -*- coding: utf-8 -*-
"""检索路由与降级测试（不依赖 Ego Lite / 网络）。

这组测试保证：Ego Lite 缺失时系统仍能工作，且降级路径真实可走。
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

_BOOT = Path(__file__).resolve().parents[1]
if str(_BOOT) not in sys.path:
    sys.path.insert(0, str(_BOOT))
import _bootstrap  # noqa: E402,F401  统一 ROOT 与编码
ROOT = _bootstrap.ROOT

import expoflow as ef
from expoflow import paths as P
from expoflow import research as R

RESULTS: list[dict] = []


def record(cid: str, name: str, ok: bool, detail: str, evidence: str = "") -> None:
    RESULTS.append({"id": cid, "name": name, "status": "pass" if ok else "fail",
                    "detail": detail, "evidence": evidence})
    print(f"[{'PASS' if ok else 'FAIL'}] {cid} {name}")
    print(f"       {detail}")


def skip(cid: str, name: str, detail: str) -> None:
    """可选依赖缺失时的跳过：既不算通过，也不算项目失败。"""
    RESULTS.append({"id": cid, "name": name, "status": "skipped",
                    "detail": detail, "evidence": ""})
    print(f"[SKIP] {cid} {name}")
    print(f"       {detail}")


# ---------------------------------------------------------------- R01 无 Ego Lite

def r01_without_ego() -> None:
    """模拟未安装 Ego Lite：把它标记为不可用，验证路由自动跳过且系统照常工作。"""
    backend = R.get_backend("ego_lite")
    if backend is None:
        record("R01", "未安装 Ego Lite 时正常运行", False,
               "ego_lite 后端未注册（适配器加载失败）")
        return

    # 构造「ego 不可用」的状态集合，注入路由（不修改进程环境，避免干扰其它用例）
    real_statuses = {s.id: s for s in R.available_backends()}
    simulated = dict(real_statuses)
    simulated["ego_lite"] = R.BackendStatus(
        "ego_lite", "Ego Lite（浏览器渲染）", False,
        "未安装 Ego Lite（可选）")

    order = R.resolve_backends(statuses=simulated)
    skipped = "ego_lite" not in order
    others_still_usable = any(b in order for b in ("web_fetch", "local_files"))
    mode = R.assess_mode(simulated)

    # 真实探测也要确认：本机 ego 是否可用（用于对照）
    real_ego = real_statuses.get("ego_lite")
    real_present = bool(real_ego and real_ego.available)

    ok = skipped and others_still_usable
    record("R01", "未安装 Ego Lite 时正常运行", ok,
           f"注入不可用状态后：路由={order}，已跳过 ego_lite={skipped}，"
           f"仍有可用后端={others_still_usable}，模式降级为 {mode}"
           f"（本机 ego 实际存在={real_present}）",
           evidence=json.dumps({"injected_order": order, "mode": mode},
                               ensure_ascii=False))


# ---------------------------------------------------------------- R02 Ego Lite 可用

def r02_ego_available() -> None:
    """Ego Lite 是可选后端：未安装时跳过，不判失败。

    CI 环境（Linux/macOS/Windows runner）都没有 Ego Lite，
    把它当成失败会让"可选依赖"变成"必装依赖"，与本项目定位矛盾。
    """
    backend = R.get_backend("ego_lite")
    if backend is None:
        record("R02", "Ego Lite 可用时调用", False, "后端未注册", "")
        return
    status = backend.probe()
    if not status.available:
        skip("R02", "Ego Lite 可用时调用",
             f"本机未安装或不可用（可选后端，跳过）：{status.reason}")
        return
    try:
        res = R.fetch("https://www.stats.gov.cn/", preferred=["ego_lite"],
                      extract="meta", timeout_ms=40000)
        ok = res.ok and res.backend == "ego_lite" and bool(res.title)
        record("R02", "Ego Lite 可用时调用", ok,
               f"backend={res.backend} title={res.title!r} chars={res.chars}",
               evidence=str(res.final_url))
    except Exception as exc:  # noqa: BLE001
        record("R02", "Ego Lite 可用时调用", False, f"{type(exc).__name__}: {exc}")


# ---------------------------------------------------------------- R03 本地资料后端

def r03_local_files() -> None:
    inbox = ROOT / "knowledge" / "inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    sample = inbox / "_routing_test.txt"
    sample.write_text("苏州 2025 年地区生产总值 27695.1 亿元（测试用本地资料）",
                      encoding="utf-8")
    try:
        res = R.fetch("_routing_test.txt", preferred=["local_files"])
        ok = res.ok and "27695.1" in res.text and res.backend == "local_files"
        record("R03", "本地资料检索（离线）", ok,
               f"backend={res.backend} chars={res.chars} 命中关键数值={'27695.1' in res.text}")
    finally:
        sample.unlink(missing_ok=True)


# ---------------------------------------------------------------- R04 降级链

def r04_fallback_chain() -> None:
    """强制让首选后端失败，验证自动降级到下一个可用后端。"""
    inbox = ROOT / "knowledge" / "inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    sample = inbox / "_fallback_test.txt"
    sample.write_text("降级测试文本：EXPOFLOW_FALLBACK_OK", encoding="utf-8")

    class BrokenBackend(R.Backend):
        id = "broken_test"
        label = "故意失败的后端"
        requires_network = True

        def probe(self):
            return R.BackendStatus(self.id, self.label, True, "测试用")

        def fetch(self, url, *, extract="text", timeout_ms=45000, **kw):
            return R.FetchResult(False, self.id, url, error="注入失败")

    R.register(BrokenBackend())
    try:
        res = R.fetch("_fallback_test.txt",
                      preferred=["broken_test", "local_files"], max_retries=1)
        ok = res.ok and res.backend == "local_files"
        attempts = [a["backend"] for a in res.attempts]
        record("R04", "检索失败自动降级", ok,
               f"尝试链={attempts}，最终成功于 {res.backend}",
               evidence=json.dumps(res.attempts, ensure_ascii=False)[:400])
    finally:
        R._REGISTRY.pop("broken_test", None)
        sample.unlink(missing_ok=True)


# ---------------------------------------------------------------- R05 全部失败

def r05_all_fail() -> None:
    res = R.fetch("https://invalid.invalid.expoflow.test/", preferred=["web_fetch"],
                  max_retries=1, timeout_ms=5000)
    ok = (not res.ok) and bool(res.error) and res.attempts
    record("R05", "全部后端失败时明确报错", ok,
           f"ok={res.ok}, error={(res.error or '')[:80]}, attempts={len(res.attempts)}")


# ---------------------------------------------------------------- R06 离线模式

def r06_offline_mode() -> None:
    inbox = ROOT / "knowledge" / "inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    sample = inbox / "_offline_test.md"
    sample.write_text("# 离线资料\n苏州常住人口 1304.77 万人。", encoding="utf-8")
    try:
        # 离线模式只能走 local_files
        order = R.resolve_backends(mode="offline")
        only_local = order == ["local_files"]
        res = R.fetch("_offline_test.md", mode="offline")
        ok = only_local and res.ok and res.backend == "local_files"
        record("R06", "无联网能力时离线运行", ok,
               f"离线路由={order}，检索成功={res.ok}，后端={res.backend}")
    finally:
        sample.unlink(missing_ok=True)


# ---------------------------------------------------------------- R07 自定义后端

def r07_custom_backend() -> None:
    class CustomBackend(R.Backend):
        id = "custom_test"
        label = "自定义检索服务"
        requires_network = False

        def probe(self):
            return R.BackendStatus(self.id, self.label, True, "用户自定义")

        def fetch(self, url, *, extract="text", timeout_ms=45000, **kw):
            return R.FetchResult(True, self.id, url, final_url=url,
                                 title="custom", text=f"自定义结果:{url}")

    R.register(CustomBackend())
    try:
        res = R.fetch("anything", preferred=["custom_test"])
        ok = res.ok and res.backend == "custom_test" and "自定义结果" in res.text
        record("R07", "自定义检索工具配置", ok,
               f"自定义后端可用并可被指定为优先：backend={res.backend}")
    finally:
        R._REGISTRY.pop("custom_test", None)


# ---------------------------------------------------------------- R08 优先级可配置

def r08_priority_config() -> None:
    default_order = R.P.conf("research.priority", [])
    # 自定义优先列表
    order = R.resolve_backends(preferred=["local_files", "web_fetch"])
    ok = order[:2] == ["local_files", "web_fetch"] and bool(default_order)
    record("R08", "检索优先级可调整", ok,
           f"默认优先级={default_order}；覆盖后={order}")


# ---------------------------------------------------------------- R09 模式判定

def r09_mode_assessment() -> None:
    caps = R.detect_capabilities()
    mode = caps["mode"]
    statuses = {b["id"]: R.BackendStatus(b["id"], b["label"], b["available"], b["reason"])
                for b in caps["backends"]}
    # 构造三种场景
    offline_statuses = {"local_files": statuses["local_files"]}
    offline_mode = R.assess_mode(offline_statuses)
    ok = offline_mode == "offline" and mode in ("basic", "enhanced", "offline")
    record("R09", "运行模式判定", ok,
           f"当前={mode}；仅本地资料时={offline_mode}（应为 offline）")


# ---------------------------------------------------------------- R10 超时与重试

def r10_timeout_retry() -> None:
    calls = {"n": 0}

    class SlowBackend(R.Backend):
        id = "slow_test"
        label = "慢速后端"
        requires_network = False

        def probe(self):
            return R.BackendStatus(self.id, self.label, True, "测试")

        def fetch(self, url, *, extract="text", timeout_ms=45000, **kw):
            calls["n"] += 1
            return R.FetchResult(False, self.id, url, error=f"尝试 {calls['n']} 失败")

    R.register(SlowBackend())
    try:
        R.fetch("x", preferred=["slow_test"], max_retries=3)
        ok = calls["n"] == 3
        record("R10", "有限次数重试", ok,
               f"配置 max_retries=3，实际尝试 {calls['n']} 次")
    finally:
        R._REGISTRY.pop("slow_test", None)


CASES = [r01_without_ego, r02_ego_available, r03_local_files, r04_fallback_chain,
         r05_all_fail, r06_offline_mode, r07_custom_backend, r08_priority_config,
         r09_mode_assessment, r10_timeout_retry]


def main() -> int:
    print("ExpoFlow 检索路由测试")
    print("=" * 70)
    for fn in CASES:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            import traceback
            record(fn.__name__, fn.__doc__ or fn.__name__, False,
                   f"{type(exc).__name__}: {exc}",
                   evidence=traceback.format_exc()[-600:])
    passed = sum(1 for r in RESULTS if r["status"] == "pass")
    skipped = sum(1 for r in RESULTS if r["status"] == "skipped")
    failed = sum(1 for r in RESULTS if r["status"] == "fail")
    print("=" * 70)
    print(f"通过 {passed} / 失败 {failed} / 跳过 {skipped}（共 {len(RESULTS)}）")
    out = ROOT / "tests" / "results_routing.json"
    P.write_json(out, {"run_at": P.now_iso(), "passed": passed, "failed": failed,
                       "skipped": skipped, "results": RESULTS})
    print(f"写入 {out}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
