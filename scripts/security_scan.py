# -*- coding: utf-8 -*-
"""发布前安全审核：敏感信息扫描 + 仓库卫生检查。

设计说明：
- 环境无 gitleaks 时，本脚本提供等效的基础扫描（不擅自安装第三方工具）。
- 覆盖：API Key、私钥、密码、Token、真实项目数据、凭据文件名。
- 同时检查 .gitignore 是否真的排除了敏感路径。

用法：
    python scripts/security_scan.py            # 扫描工作区
    python scripts/security_scan.py --json     # 机器可读输出
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# ---------------------------------------------------------------- 规则

SECRET_PATTERNS: list[tuple[str, str, str]] = [
    ("AWS Access Key", r"AKIA[0-9A-Z]{16}", "critical"),
    ("AWS Secret Key", r"aws_secret_access_key\s*[=:]\s*['\"]?[A-Za-z0-9/+=]{40}", "critical"),
    ("GitHub Token", r"gh[pousr]_[A-Za-z0-9]{36,}", "critical"),
    ("GitHub Fine-grained", r"github_pat_[A-Za-z0-9_]{82}", "critical"),
    ("OpenAI Key", r"sk-[A-Za-z0-9]{32,}", "critical"),
    ("Anthropic Key", r"sk-ant-[A-Za-z0-9\-_]{32,}", "critical"),
    ("Generic API Key", r"(?i)(api[_-]?key|apikey)\s*[=:]\s*['\"][A-Za-z0-9\-_]{16,}['\"]", "high"),
    ("Generic Secret", r"(?i)(secret|password|passwd|pwd)\s*[=:]\s*['\"][^'\"]{8,}['\"]", "high"),
    ("Private Key", r"-----BEGIN (RSA |EC |OPENSSH |PGP )?PRIVATE KEY-----", "critical"),
    ("Slack Token", r"xox[baprs]-[0-9A-Za-z\-]{10,}", "critical"),
    ("Google API Key", r"AIza[0-9A-Za-z\-_]{35}", "critical"),
    ("Bearer Token", r"(?i)bearer\s+[A-Za-z0-9\-._~+/]{20,}", "medium"),
    ("JWT", r"eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}", "medium"),
    ("DB Connection String", r"(?i)(mysql|postgres|mongodb|redis)://[^:\s]+:[^@\s]+@", "critical"),
]

# 已知安全的占位值（不计为问题）
SAFE_PLACEHOLDERS = {
    "your_api_key", "your-key", "xxx", "changeme", "placeholder",
    "<your-key>", "${your_api_key}", "example", "test", "dummy",
    "security@expoflow.example", "gho_***", "sk-***",
}

# 必须被 .gitignore 排除的路径
MUST_IGNORE = [
    "projects/*/project.json",
    "logs/workflow.jsonl",
    ".env",
]

# 允许的例外文件（本身就可以提交）
ALLOWED_FILES = {
    ".env.example",
    "docs/third-party.md",
    "SECURITY.md",
    "scripts/security_scan.py",
    "tests/test_formula.py",
}

SKIP_DIRS = {
    ".git", "__pycache__", ".venv", "venv", "node_modules", ".pytest_cache",
    ".mypy_cache", ".ruff_cache", "dist", "build", ".baseline-v0-pi",
    ".smoke", ".dsh", ".pi-runtime",
}
SKIP_SUFFIXES = {".pyc", ".pyo", ".so", ".dll", ".exe", ".zip", ".gz",
                 ".jpg", ".jpeg", ".png", ".gif", ".webp", ".ico", ".ttf",
                 ".woff", ".woff2", ".duckdb", ".sqlite", ".db"}
MAX_FILE_BYTES = 2 * 1024 * 1024


def iter_files(root: Path):
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.suffix.lower() in SKIP_SUFFIXES:
            continue
        try:
            if p.stat().st_size > MAX_FILE_BYTES:
                continue
        except OSError:
            continue
        yield p


def scan_secrets(root: Path) -> list[dict]:
    findings: list[dict] = []
    for path in iter_files(root):
        rel = path.relative_to(root).as_posix()
        if rel in ALLOWED_FILES:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for name, pattern, severity in SECRET_PATTERNS:
            for m in re.finditer(pattern, text):
                snippet = m.group(0)
                # 占位值豁免
                if any(safe in snippet.lower() for safe in SAFE_PLACEHOLDERS):
                    continue
                line_no = text[: m.start()].count("\n") + 1
                findings.append({
                    "type": "secret",
                    "rule": name,
                    "severity": severity,
                    "file": rel,
                    "line": line_no,
                    "match": snippet[:60] + ("..." if len(snippet) > 60 else ""),
                })
    return findings


def scan_real_project_data(root: Path) -> list[dict]:
    """检查是否混入真实项目数据。"""
    findings: list[dict] = []
    projects = root / "projects"
    if not projects.is_dir():
        return findings
    for d in projects.iterdir():
        if not d.is_dir():
            continue
        if d.name in ("README.md", ".gitkeep"):
            continue
        # 任何含 project.json 的目录都视为真实项目数据
        if (d / "project.json").exists():
            # 检查是否是模拟项目（模拟项目允许保留但不应提交）
            try:
                proj = json.loads((d / "project.json").read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                proj = {}
            findings.append({
                "type": "project_data",
                "rule": "项目数据不应进入仓库",
                "severity": "high" if not proj.get("simulated") else "medium",
                "file": f"projects/{d.name}/",
                "line": 0,
                "match": f"simulated={proj.get('simulated')}",
            })
    return findings


def scan_gitignore(root: Path) -> list[dict]:
    """验证 .gitignore 是否覆盖必要路径。"""
    findings: list[dict] = []
    gi = root / ".gitignore"
    if not gi.exists():
        return [{"type": "config", "rule": ".gitignore 缺失", "severity": "critical",
                 "file": ".gitignore", "line": 0, "match": ""}]
    text = gi.read_text(encoding="utf-8")
    needed = {
        "projects": "projects/",
        "logs": "logs/",
        "knowledge 数据": "knowledge/*.json",
        "database": "database/*.db",
        ".env": ".env",
        "pycache": "__pycache__",
        "venv": ".venv",
    }
    for label, pattern in needed.items():
        if pattern not in text:
            findings.append({"type": "config",
                             "rule": f".gitignore 缺少 {label} 规则（{pattern}）",
                             "severity": "high", "file": ".gitignore",
                             "line": 0, "match": pattern})
    return findings


def scan_dangerous_code(root: Path) -> list[dict]:
    """检查危险模式。"""
    patterns = [
        ("eval/exec 使用", r"\b(eval|exec)\s*\(", "medium"),
        ("shell=True", r"shell\s*=\s*True", "medium"),
        ("硬编码绝对路径", r'["\'][A-Za-z]:\\\\', "low"),
        ("关闭证书校验", r"verify\s*=\s*False", "high"),
        ("pickle 反序列化", r"pickle\.loads?\s*\(", "medium"),
    ]
    findings: list[dict] = []
    for path in iter_files(root):
        rel = path.relative_to(root).as_posix()
        if not rel.endswith(".py"):
            continue
        if rel in ALLOWED_FILES:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for name, pat, sev in patterns:
            for m in re.finditer(pat, text):
                line_no = text[: m.start()].count("\n") + 1
                line = text.splitlines()[line_no - 1] if line_no <= len(text.splitlines()) else ""
                # eval 在公式求值器里被移除，若出现需人工确认
                findings.append({
                    "type": "code",
                    "rule": name,
                    "severity": sev,
                    "file": rel,
                    "line": line_no,
                    "match": line.strip()[:70],
                })
    return findings


def check_git_tracked(root: Path) -> list[dict]:
    """若在 git 仓库中，检查敏感文件是否被跟踪。"""
    import subprocess
    findings: list[dict] = []
    if not (root / ".git").exists():
        return findings
    try:
        proc = subprocess.run(["git", "ls-files"], cwd=str(root),
                              capture_output=True, text=True, timeout=60)
        files = proc.stdout.splitlines()
    except Exception:  # noqa: BLE001
        return findings

    bad_patterns = [
        (r"^projects/.+(project|status|sources)\.json$", "项目数据被跟踪"),
        (r"^logs/", "日志被跟踪"),
        (r"^knowledge/.+\.json$", "知识库被跟踪"),
        (r"\.(env|pem|key|p12)$", "凭据文件被跟踪"),
        (r"^database/.+\.(db|sqlite|duckdb)$", "数据库被跟踪"),
    ]
    for f in files:
        for pat, desc in bad_patterns:
            if re.search(pat, f):
                findings.append({"type": "git", "rule": desc, "severity": "critical",
                                 "file": f, "line": 0, "match": f})
    return findings


# ---------------------------------------------------------------- 主流程

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="ExpoFlow 发布前安全审核")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--root", default=None)
    args = ap.parse_args(argv)

    root = Path(args.root).resolve() if args.root else ROOT

    checks = {
        "secrets": scan_secrets(root),
        "project_data": scan_real_project_data(root),
        "gitignore": scan_gitignore(root),
        "code": scan_dangerous_code(root),
        "git_tracked": check_git_tracked(root),
    }
    all_findings = [f for v in checks.values() for f in v]
    critical = [f for f in all_findings if f["severity"] == "critical"]
    high = [f for f in all_findings if f["severity"] == "high"]
    medium = [f for f in all_findings if f["severity"] == "medium"]
    low = [f for f in all_findings if f["severity"] == "low"]

    report = {
        "scanned_at": datetime.now().isoformat(timespec="seconds"),
        "root": str(root),
        "files_scanned": sum(1 for _ in iter_files(root)),
        "findings": all_findings,
        "summary": {
            "critical": len(critical),
            "high": len(high),
            "medium": len(medium),
            "low": len(low),
            "total": len(all_findings),
        },
        "passed": len(critical) == 0 and len(high) == 0,
        "by_check": {k: len(v) for k, v in checks.items()},
        "note": ("gitleaks 未安装时本脚本提供等效基础扫描；"
                 "发布前建议另跑 gitleaks detect --source . --log-opts=\"--all\""),
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print("=" * 66)
        print("ExpoFlow 安全审核")
        print("=" * 66)
        print(f"扫描路径: {root}")
        print(f"文件数量: {report['files_scanned']}")
        print(f"\n按类别:")
        for k, v in report["by_check"].items():
            print(f"  {k:14s} {v} 项")

        if all_findings:
            print(f"\n发现问题（按严重度）:")
            for sev in ("critical", "high", "medium", "low"):
                items = [f for f in all_findings if f["severity"] == sev]
                if not items:
                    continue
                print(f"\n  [{sev.upper()}] {len(items)} 项")
                for f in items[:15]:
                    loc = f"{f['file']}:{f['line']}" if f["line"] else f["file"]
                    print(f"    · {f['rule']}")
                    print(f"      {loc}")
                    if f["match"]:
                        print(f"      {f['match']}")
                if len(items) > 15:
                    print(f"    ... 另有 {len(items) - 15} 项")
        else:
            print("\n未发现问题")

        print("\n" + "=" * 66)
        print(f"结论：{'通过' if report['passed'] else '需修复'}"
              f"（critical {len(critical)} / high {len(high)}）")
        print(report["note"])

    out = root / "logs" / "security_scan.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if not args.json:
        print(f"\n报告写入 {out}")

    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
