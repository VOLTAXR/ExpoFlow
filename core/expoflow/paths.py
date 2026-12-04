# -*- coding: utf-8 -*-
"""ExpoFlow 核心路径与配置解析。

设计原则：
- 不硬编码任何盘符或绝对路径，通过环境变量 / 参数 / 自动探测确定根目录。
- 配置优先级：显式参数 > 环境变量 EXPOFLOW_HOME > 当前文件向上查找 > 用户目录。
- 写入永远限制在根目录内（除非显式关闭该保护）。

对应需求：跨平台（Windows/macOS/Linux）、开源版本不硬编码 D 盘。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

MARKER = "expoflow.config.json"
ENV_HOME = "EXPOFLOW_HOME"
ENV_CONFIG = "EXPOFLOW_CONFIG"
ENV_PROJECTS = "EXPOFLOW_PROJECTS"

CST = timezone(timedelta(hours=8))


# ---------------------------------------------------------------- 根目录

def _candidate_roots() -> list[Path]:
    """按优先级给出候选根目录。"""
    out: list[Path] = []

    env = os.environ.get(ENV_HOME)
    if env:
        out.append(Path(env).expanduser())

    # 从当前文件向上查找带标记文件或 core/ 的目录
    here = Path(__file__).resolve()
    for parent in [here.parent, *here.parents]:
        if (parent / MARKER).exists() or (parent / "core" / "expo").is_dir():
            out.append(parent)
            break

    # 当前工作目录链
    cwd = Path.cwd().resolve()
    for parent in [cwd, *cwd.parents]:
        if (parent / MARKER).exists():
            out.append(parent)
            break

    return out


def find_root(explicit: str | Path | None = None) -> Path:
    if explicit:
        return Path(explicit).expanduser().resolve()
    for cand in _candidate_roots():
        if cand and cand.exists():
            return cand
    # 最后兜底：包的上两级（core/expo -> 仓库根）
    return Path(__file__).resolve().parents[2]


ROOT: Path = find_root()


def set_root(path: str | Path) -> Path:
    """运行时切换根目录（供 CLI --home 与测试使用）。"""
    global ROOT, _CONFIG_CACHE
    ROOT = Path(path).expanduser().resolve()
    _CONFIG_CACHE = None
    return ROOT


def sub(name: str) -> Path:
    return ROOT / name


def projects_root() -> Path:
    env = os.environ.get(ENV_PROJECTS)
    if env:
        return Path(env).expanduser().resolve()
    return ROOT / "projects"


# ---------------------------------------------------------------- 配置

_CONFIG_CACHE: dict | None = None
_DEFAULT_CONFIG: dict = {
    "version": "1.0",
    "paths": {},
    "paths": {},
    "runtime": {},
    "research": {
        "priority": [
            "user_specified",
            "agent_native",
            "ego_lite",
            "search_mcp",
            "web_fetch",
            "local_files",
        ],
        "min_interval_ms": 2500,
        "max_concurrent": 2,
        "timeout_ms": 45000,
        "max_retries": 2,
        "respect_robots": True,
        "allowed_schemes": ["https", "http"],
    },
    "data_class": [
        {"id": "official_statistics", "label": "官方统计", "trust": 0.95},
        {"id": "enterprise_disclosure", "label": "企业公开披露", "trust": 0.85},
        {"id": "third_party_research", "label": "第三方研究", "trust": 0.65},
        {"id": "user_provided", "label": "用户提供", "trust": 0.60},
        {"id": "model_estimate", "label": "模型预测", "trust": 0.30},
        {"id": "unverified", "label": "未验证信息", "trust": 0.10},
    ],
    "verify_status": ["unverified", "single_source", "cross_verified",
                      "official_confirmed", "conflicted"],
    "freshness": {
        "population_months": 24,
        "gdp_months": 15,
        "income_months": 15,
        "consumption_months": 15,
        "mall_operation_months": 12,
        "event_case_months": 30,
        "robot_product_months": 12,
        "default_months": 18,
    },
    "scenarios": {
        "conservative": {"label": "保守", "factor_attendance": 0.75, "factor_conversion": 0.80},
        "base": {"label": "基准", "factor_attendance": 1.00, "factor_conversion": 1.00},
        "optimistic": {"label": "乐观", "factor_attendance": 1.20, "factor_conversion": 1.15},
    },
    "workflow": {
        "stages": ["init", "prerequisites", "collect", "clean", "cross_validate",
                   "market_analysis", "competitor_analysis", "audience_analysis",
                   "financial_model", "planning", "human_confirm", "deliver",
                   "quality_audit", "archive"],
        "max_retry": 3,
        "retry_backoff_seconds": 2,
        "human_gate_stages": ["human_confirm"],
    },
    "human_required": [
        "实际项目预算", "商场内部经营数据", "机器人设备清单", "最终商业模式",
        "最终展会策划方向", "对外正式交付", "付费服务采购", "敏感配置修改",
    ],
    "branding": {
        "primary": "#FFFFFF",
        "secondary": "#111111",
        "accent": "#1F4E79",
        "risk": "#C00000",
        "font_cn": "Microsoft YaHei",
        "font_en": "Arial",
        "palette_order": ["#1F4E79", "#2E75B6", "#8FAADC", "#BFBFBF", "#595959"],
    },
}


def _deep_merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def _load_config_file() -> dict:
    explicit = os.environ.get(ENV_CONFIG)
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit).expanduser())
    candidates += [
        ROOT / "config" / "expoflow.yaml",
        ROOT / "config" / "expoflow.yml",
        ROOT / "config" / "expoflow.json",
        ROOT / "config" / "project.yaml",
    ]
    for path in candidates:
        if not path.exists():
            continue
        try:
            if path.suffix in (".yaml", ".yml"):
                import yaml
                with path.open("r", encoding="utf-8") as fh:
                    data = yaml.safe_load(fh) or {}
            else:
                data = json.loads(path.read_text(encoding="utf-8"))
            data["_config_path"] = str(path)
            return data
        except Exception:  # noqa: BLE001 - 配置文件损坏时回退内置默认
            continue
    return {}


def config() -> dict:
    global _CONFIG_CACHE
    if _CONFIG_CACHE is None:
        _CONFIG_CACHE = _deep_merge(_DEFAULT_CONFIG, _load_config_file())
    return _CONFIG_CACHE


def conf(path: str, default: Any = None) -> Any:
    node: Any = config()
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    return node


def reload_config() -> dict:
    global _CONFIG_CACHE
    _CONFIG_CACHE = None
    return config()


# ---------------------------------------------------------------- 时间

def now_cst() -> datetime:
    return datetime.now(CST)


def today() -> str:
    return now_cst().strftime("%Y-%m-%d")


def now_iso() -> str:
    return now_cst().isoformat(timespec="seconds")


def stamp() -> str:
    return now_cst().strftime("%Y%m%d-%H%M%S")


# ---------------------------------------------------------------- 写入保护

class OutsideWorkspaceError(RuntimeError):
    """试图写入工作区之外。"""


WRITE_GUARD = os.environ.get("EXPOFLOW_WRITE_GUARD", "1") != "0"


def assert_in_workspace(target: Path) -> Path:
    resolved = Path(target).resolve()
    if not WRITE_GUARD:
        return resolved
    try:
        resolved.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise OutsideWorkspaceError(
            f"拒绝写入工作区之外：{resolved}（允许根目录 {ROOT}）。"
            f"如确需写入外部路径，请显式设置 EXPOFLOW_WRITE_GUARD=0。"
        ) from exc
    return resolved


def write_text(path: Path, text: str) -> Path:
    p = assert_in_workspace(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, p)
    return p


def write_json(path: Path, obj: Any) -> Path:
    return write_text(path, json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def read_json(path: Path, default: Any = None) -> Any:
    p = Path(path)
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON 解析失败 {p}: {exc}") from exc


# ---------------------------------------------------------------- JSONL

def append_jsonl(path: Path, obj: Any) -> Path:
    p = assert_in_workspace(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False) + "\n")
    return p


def read_jsonl(path: Path) -> list[dict]:
    p = Path(path)
    if not p.exists():
        return []
    rows: list[dict] = []
    with p.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


# ---------------------------------------------------------------- 哈希

def content_hash(*parts: Any) -> str:
    raw = "\u0001".join("" if p is None else str(p).strip().lower() for p in parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", "", str(value)).lower()


def slugify(value: str, max_len: int = 60) -> str:
    """跨平台安全的目录名（Windows 禁用字符 + 保留名）。"""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", str(value)).strip(" .")
    cleaned = re.sub(r"\s+", "-", cleaned)
    reserved = {"CON", "PRN", "AUX", "NUL",
                *{f"COM{i}" for i in range(1, 10)},
                *{f"LPT{i}" for i in range(1, 10)}}
    if cleaned.upper() in reserved:
        cleaned = f"_{cleaned}"
    return cleaned[:max_len] or "unnamed"


# ---------------------------------------------------------------- 项目

PROJECT_SUBDIRS = [
    "00-项目需求", "01-原始数据", "02-市场调研", "03-竞品分析",
    "04-用户分析", "05-数据测算", "06-展会策划", "07-交付文件",
    "08-质量审核", "09-项目复盘",
]


def list_projects() -> list[str]:
    root = projects_root()
    if not root.exists():
        return []
    return sorted(p.name for p in root.iterdir()
                  if p.is_dir() and (p / "project.json").exists())


def project_dir(project_id: str) -> Path:
    p = projects_root() / project_id
    if not p.exists():
        raise FileNotFoundError(f"项目不存在：{project_id}")
    return p


def make_project_id(city: str, mall: str, seq: str | None = None) -> str:
    city_s = slugify(city, 24)
    mall_s = slugify(mall, 24)
    if not city_s or not mall_s:
        raise ValueError("城市与商场名称不能为空")
    if not seq:
        existing = [n for n in list_projects() if n.startswith(f"{city_s}-{mall_s}-")]
        seq = f"{len(existing) + 1:03d}"
    seq_s = re.sub(r"[^A-Za-z0-9]", "", str(seq).upper()) or "001"
    return f"{city_s}-{mall_s}-{seq_s}"


# ---------------------------------------------------------------- 日志

def log_event(project_id: str | None, stage: str, level: str,
              message: str, **extra: Any) -> dict:
    entry = {
        "ts": now_iso(), "project": project_id,
        "stage": stage, "level": level, "message": message,
    }
    if extra:
        entry["extra"] = extra
    try:
        append_jsonl(ROOT / "logs" / "workflow.jsonl", entry)
        if project_id:
            pdir = projects_root() / project_id
            if pdir.exists():
                append_jsonl(pdir / "execution.log.jsonl", entry)
    except (OSError, OutsideWorkspaceError):
        pass
    return entry


def read_log(project_id: str | None = None, limit: int = 200) -> list[dict]:
    path = (projects_root() / project_id / "execution.log.jsonl") if project_id \
        else (ROOT / "logs" / "workflow.jsonl")
    return read_jsonl(path)[-limit:]


# ---------------------------------------------------------------- CLI 输出

def fail(message: str, code: int = 1) -> None:
    print(f"[ERROR] {message}", file=sys.stderr)
    raise SystemExit(code)


def ok(message: str) -> None:
    print(f"[OK] {message}")


def info(message: str) -> None:
    print(f"[..] {message}")
