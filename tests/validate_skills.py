# -*- coding: utf-8 -*-
"""Skills 校验：按 Agent Skills 规范检查 frontmatter 与结构。

规范要点（agentskills.io）：
- 目录含 SKILL.md
- name: 小写字母/数字/连字符，无首尾或连续连字符，≤64 字符
- description: ≤1024 字符，必须说明做什么与何时用
- 目录名应与 name 一致（可移植性要求）
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

_BOOT = Path(__file__).resolve().parents[1]
if str(_BOOT) not in sys.path:
    sys.path.insert(0, str(_BOOT))
import _bootstrap  # noqa: E402,F401  统一 ROOT 与编码
ROOT = _bootstrap.ROOT
SKILLS_DIR = ROOT / "skills"

REQUIRED = ["expo-manager", "city-research", "mall-research", "robot-expo-research",
            "audience-analysis", "data-modeling", "expo-planning",
            "report-generator", "quality-audit", "project-review"]

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def parse_frontmatter(text: str) -> tuple[dict, str]:
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end < 0:
        return {}, text
    block = text[3:end].strip()
    body = text[end + 4:]
    data: dict = {}
    key = None
    for line in block.splitlines():
        if not line.strip():
            continue
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*:", line):
            key, _, val = line.partition(":")
            key = key.strip()
            data[key] = val.strip()
        elif line.startswith((" ", "\t")) and key:
            data[key] = (str(data.get(key, "")) + " " + line.strip()).strip()
    return data, body


def check_skill(path: Path) -> dict:
    issues: list[str] = []
    md = path / "SKILL.md"
    if not md.exists():
        return {"skill": path.name, "ok": False, "issues": ["缺少 SKILL.md"]}

    text = md.read_text(encoding="utf-8")
    fm, body = parse_frontmatter(text)

    if not fm:
        issues.append("缺少 frontmatter")
    name = fm.get("name", "")
    desc = fm.get("description", "")

    if not name:
        issues.append("缺少 name")
    else:
        if not NAME_RE.match(name):
            issues.append(f"name 不合规：{name!r}（须小写+连字符）")
        if len(name) > 64:
            issues.append(f"name 过长：{len(name)}")
        if name != path.name:
            issues.append(f"name 与目录名不一致：{name} vs {path.name}")

    if not desc:
        issues.append("缺少 description")
    elif len(desc) > 1024:
        issues.append(f"description 过长：{len(desc)}")
    elif len(desc) < 40:
        issues.append(f"description 过短（{len(desc)}），可能不足以路由")

    # 内容完整性
    sections = {
        "输入": any(k in body for k in ("## 输入", "## Input")),
        "输出": any(k in body for k in ("## 输出", "## Output", "## 产物")),
        "验收标准": any(k in body for k in ("## 验收标准", "## 验收", "验收标准")),
        "执行规范": any(k in body for k in ("## 执行规范", "## 执行", "## 操作", "## 策划产出")),
    }
    for sec, present in sections.items():
        if not present:
            issues.append(f"缺少「{sec}」章节")

    # 不得依赖 Pi 专属工具名
    forbidden = ["pi.registerTool", "pi.registerCommand", "ctx.ui.",
                 "from \"@earendil-works/pi-coding-agent\"", "Pi Extension"]
    for f in forbidden:
        if f in body:
            issues.append(f"引用了 Pi 专属接口：{f}")

    return {
        "skill": path.name,
        "ok": not issues,
        "issues": issues,
        "name": name,
        "desc_len": len(desc),
        "body_len": len(body),
        "sections": sections,
    }


def main() -> int:
    skills = sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir())
    results = [check_skill(p) for p in skills]

    print(f"Skills 目录：{SKILLS_DIR}")
    print(f"发现 {len(results)} 个\n" + "=" * 70)
    for r in results:
        mark = "OK  " if r["ok"] else "FAIL"
        print(f"[{mark}] {r['skill']:22s} name={r.get('name','?'):22s} desc={r.get('desc_len',0):4d}")
        for i in r["issues"]:
            print(f"        - {i}")

    found = {r["skill"] for r in results}
    missing_req = [k for k in REQUIRED if k not in found]
    if missing_req:
        print(f"\n缺少必需 Skill：{missing_req}")

    failed = [r for r in results if not r["ok"]]
    print("=" * 70)
    print(f"通过 {len(results) - len(failed)} / 失败 {len(failed)}；必需项缺失 {len(missing_req)}")

    out = ROOT / "tests" / "results_skills.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "checked_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "total": len(results),
        "passed": len(results) - len(failed),
        "failed": len(failed),
        "missing_required": missing_req,
        "results": results,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"写入 {out}")
    return 0 if not failed and not missing_req else 1


if __name__ == "__main__":
    raise SystemExit(main())
