# -*- coding: utf-8 -*-
"""工作流编排引擎。

对应需求第八阶段：
- 固定阶段顺序，依赖阶段顺序执行，独立调研可并行。
- 每阶段保存状态（status.json + 阶段快照）。
- 失败不跳过必要阶段；支持断点续跑；支持单阶段重跑。
- 人工闸门（human_confirm）未通过时向下游阻塞。
"""
from __future__ import annotations

import importlib
import json
import traceback
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Callable

from . import paths as core

STAGES: list[str] = core.conf("workflow.stages", [])

STAGE_LABELS = {
    "init": "初始化项目",
    "prerequisites": "检查必要资料",
    "collect": "Ego Lite 数据采集",
    "clean": "数据清洗",
    "cross_validate": "数据交叉验证",
    "market_analysis": "市场分析",
    "competitor_analysis": "竞品分析",
    "audience_analysis": "用户分析",
    "financial_model": "数据测算",
    "planning": "展会策划",
    "human_confirm": "人工确认",
    "deliver": "生成交付文件",
    "quality_audit": "质量审核",
    "archive": "项目归档",
}

# 阶段依赖：下游必须在这些阶段完成后才能跑
DEPENDS: dict[str, list[str]] = {
    "init": [],
    "prerequisites": ["init"],
    "collect": ["prerequisites"],
    "clean": ["collect"],
    "cross_validate": ["clean"],
    "market_analysis": ["cross_validate"],
    "competitor_analysis": ["cross_validate"],
    "audience_analysis": ["cross_validate"],
    "financial_model": ["market_analysis"],
    "planning": ["financial_model", "audience_analysis", "competitor_analysis"],
    "human_confirm": ["planning"],
    "deliver": ["human_confirm"],
    "quality_audit": ["deliver"],
    "archive": ["quality_audit"],
}

# 不能被跳过的阶段
NON_SKIPPABLE = {"init", "prerequisites", "collect", "clean", "financial_model",
                 "planning", "human_confirm", "deliver", "quality_audit"}

# 各阶段产物所在子目录
STAGE_OUTPUT_DIR = {
    "init": "00-项目需求",
    "prerequisites": "00-项目需求",
    "collect": "01-原始数据",
    "clean": "01-原始数据",
    "cross_validate": "02-市场调研",
    "market_analysis": "02-市场调研",
    "competitor_analysis": "03-竞品分析",
    "audience_analysis": "04-用户分析",
    "financial_model": "05-数据测算",
    "planning": "06-展会策划",
    "human_confirm": "06-展会策划",
    "deliver": "07-交付文件",
    "quality_audit": "08-质量审核",
    "archive": "09-项目复盘",
}


class StageBlocked(RuntimeError):
    """阶段被上游依赖或人工闸门阻塞。"""


def _status_path(project_id: str) -> Path:
    return core.project_dir(project_id) / "status.json"


def load_status(project_id: str) -> dict:
    st = core.read_json(_status_path(project_id), default=None)
    if st is None:
        st = {
            "schema": "ai-expo.status/1.0",
            "project_id": project_id,
            "created_at": core.now_iso(),
            "updated_at": core.now_iso(),
            "stages": {s: {"status": "pending", "attempts": 0} for s in STAGES},
            "human_gate": {"approved": False, "approved_at": None, "by": None, "note": None},
            "current": None,
            "history": [],
        }
        core.write_json(_status_path(project_id), st)
    else:
        # 保持阶段集合与配置同步（新增阶段补齐）
        for s in STAGES:
            st.setdefault("stages", {}).setdefault(s, {"status": "pending", "attempts": 0})
    return st


def save_status(project_id: str, st: dict) -> None:
    st["updated_at"] = core.now_iso()
    core.write_json(_status_path(project_id), st)


def stage_status(project_id: str, stage: str) -> str:
    st = load_status(project_id)
    return st["stages"].get(stage, {}).get("status", "pending")


def set_stage(project_id: str, stage: str, status: str, **extra: Any) -> dict:
    st = load_status(project_id)
    node = st["stages"].setdefault(stage, {"status": "pending", "attempts": 0})
    node["status"] = status
    node["updated_at"] = core.now_iso()
    if status in ("running",):
        node["started_at"] = core.now_iso()
    if status in ("done", "failed", "blocked", "skipped"):
        node["finished_at"] = core.now_iso()
    node.update(extra)
    if status == "running":
        st["current"] = stage
    st.setdefault("history", []).append(
        {"ts": core.now_iso(), "stage": stage, "status": status,
         "detail": {k: v for k, v in extra.items() if k != "error"}}
    )
    save_status(project_id, st)
    return st


def check_dependencies(project_id: str, stage: str, force: bool = False) -> list[str]:
    """返回未满足的依赖阶段。force 时忽略。"""
    deps = DEPENDS.get(stage, [])
    st = load_status(project_id)
    unmet = [d for d in deps if st["stages"].get(d, {}).get("status") not in ("done", "skipped")]
    if unmet and not force:
        return unmet
    return []


def check_human_gate(project_id: str, stage: str) -> None:
    """需要人工确认的下游阶段，闸门未开则阻塞。"""
    if stage in ("deliver", "quality_audit", "archive"):
        st = load_status(project_id)
        gate = st.get("human_gate", {})
        if not gate.get("approved"):
            raise StageBlocked(
                f"阶段 {stage}（{STAGE_LABELS.get(stage, stage)}）被人工闸门阻塞："
                "策划方向与实际预算/设备清单需人工确认后再生成对外文件。"
                "使用 `expo.py approve <project> --note '...'` 确认后继续。"
            )


# ---------------------------------------------------------------- 阶段执行

Runner = Callable[[str, dict], dict]


class Workflow:
    def __init__(self, project_id: str):
        self.project_id = project_id
        self.max_retry = int(core.conf("workflow.max_retry", 3))
        self.backoff = int(core.conf("workflow.retry_backoff_seconds", 2))

    # -------------------------------------------------- 单阶段

    def run_stage(self, stage: str, runner: Runner | None = None,
                  force: bool = False, retry: bool = True) -> dict:
        import time

        if stage not in STAGES:
            raise ValueError(f"未知阶段：{stage}；可用：{', '.join(STAGES)}")

        st = load_status(self.project_id)
        if st["stages"].get(stage, {}).get("status") == "done" and not force:
            return {"stage": stage, "status": "done", "skipped": True,
                    "message": "已完成，未重跑（用 --force 强制重跑）"}

        unmet = check_dependencies(self.project_id, stage, force=force)
        if unmet:
            set_stage(self.project_id, stage, "blocked", unmet=unmet)
            core.log_event(self.project_id, stage, "error", "依赖未满足", unmet=unmet)
            raise StageBlocked(
                f"阶段 {stage}（{STAGE_LABELS.get(stage, stage)}）的依赖未完成："
                + "、".join(f"{d}({STAGE_LABELS.get(d, d)})" for d in unmet)
            )

        try:
            check_human_gate(self.project_id, stage)
        except StageBlocked as exc:
            set_stage(self.project_id, stage, "blocked", reason=str(exc))
            core.log_event(self.project_id, stage, "error", str(exc))
            raise

        if runner is None:
            runner = _default_runner(stage)

        # 每次调用独立计数本轮重试；历史累计次数单独记录，避免耗尽后无法再跑
        prior_attempts = int(st["stages"].get(stage, {}).get("attempts", 0))
        round_attempts = 0
        limit = self.max_retry if retry else 1
        last_err = None
        while round_attempts < limit:
            round_attempts += 1
            total_attempts = prior_attempts + round_attempts
            set_stage(self.project_id, stage, "running", attempts=total_attempts)
            core.log_event(self.project_id, stage, "info",
                           f"开始执行 {STAGE_LABELS.get(stage, stage)}"
                           f"（本轮第 {round_attempts} 次，累计 {total_attempts} 次）")
            try:
                out = runner(self.project_id, {}) or {}
                set_stage(self.project_id, stage, "done", attempts=total_attempts,
                          output=out.get("summary") or out)
                core.log_event(self.project_id, stage, "info",
                               f"完成 {STAGE_LABELS.get(stage, stage)}", output=out.get("summary"))
                return {"stage": stage, "status": "done", "attempts": round_attempts,
                        "total_attempts": total_attempts, "output": out}
            except StageBlocked:
                raise
            except Exception as exc:  # noqa: BLE001
                last_err = f"{type(exc).__name__}: {exc}"
                core.log_event(self.project_id, stage, "error",
                               f"本轮第 {round_attempts} 次失败：{last_err}",
                               trace=traceback.format_exc()[-2000:])
                if round_attempts < limit and retry:
                    time.sleep(self.backoff * round_attempts)

        set_stage(self.project_id, stage, "failed",
                  attempts=prior_attempts + round_attempts, error=last_err)
        return {"stage": stage, "status": "failed", "attempts": round_attempts,
                "total_attempts": prior_attempts + round_attempts, "error": last_err}

    # -------------------------------------------------- 全流程

    def run_all(self, stages: list[str] | None = None, force: bool = False) -> dict:
        targets = stages or STAGES
        results = []
        for stage in targets:
            try:
                results.append(self.run_stage(stage, force=force))
            except StageBlocked as exc:
                results.append({"stage": stage, "status": "blocked", "error": str(exc)})
                core.log_event(self.project_id, stage, "error", f"流程中断：{exc}")
                break
        return {
            "project_id": self.project_id,
            "finished_at": core.now_iso(),
            "results": results,
            "status": self.summary(),
        }

    # -------------------------------------------------- 断点续跑

    def resume(self) -> dict:
        st = load_status(self.project_id)
        pending = [s for s in STAGES
                   if st["stages"].get(s, {}).get("status") not in ("done", "skipped")]
        core.log_event(self.project_id, "resume", "info",
                       f"断点续跑，待执行 {len(pending)} 个阶段", pending=pending)
        return self.run_all(stages=pending)

    def reset_from(self, stage: str, include_self: bool = True) -> list[str]:
        """把某阶段及其下游重置为 pending，用于重跑。"""
        if stage not in STAGES:
            raise ValueError(f"未知阶段：{stage}")
        idx = STAGES.index(stage)
        affected = STAGES[idx if include_self else idx + 1:]
        st = load_status(self.project_id)
        for s in affected:
            st["stages"][s] = {"status": "pending", "attempts": 0}
        save_status(self.project_id, st)
        core.log_event(self.project_id, stage, "warn",
                       f"重置阶段：{', '.join(affected)}")
        return affected

    # -------------------------------------------------- 汇总

    def summary(self) -> dict:
        st = load_status(self.project_id)
        counts: dict[str, int] = {}
        for s in STAGES:
            s_status = st["stages"].get(s, {}).get("status", "pending")
            counts[s_status] = counts.get(s_status, 0) + 1
        done = [s for s in STAGES if st["stages"].get(s, {}).get("status") == "done"]
        return {
            "total": len(STAGES),
            "by_status": counts,
            "done_stages": done,
            "next": next((s for s in STAGES
                          if st["stages"].get(s, {}).get("status") not in ("done", "skipped")), None),
            "human_gate": st.get("human_gate", {}),
        }


# ---------------------------------------------------------------- 默认执行器

def _default_runner(stage: str) -> Runner:
    """延迟导入，避免循环依赖。"""
    def runner(project_id: str, ctx: dict) -> dict:
        fn = lookup_stage(stage)
        if fn is None:
            raise NotImplementedError(f"阶段 {stage} 尚未实现执行器")
        return fn(project_id, ctx)
    return runner


def lookup_stage(stage: str) -> Callable | None:
    """阶段执行器分模块存放，统一查找。"""
    import importlib

    for modname in (".stages", ".deliver", ".audit"):
        try:
            mod = importlib.import_module(modname, __package__)
        except ImportError:
            continue
        fn = getattr(mod, f"stage_{stage}", None)
        if fn is not None:
            return fn
    return None
