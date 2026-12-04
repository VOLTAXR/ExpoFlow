# -*- coding: utf-8 -*-
"""把真实终端输出渲染成图（图文教程用）。

原则：
- 只渲染**实际执行过的命令与真实输出**，不编造任何界面或结果。
- 白底、黑字、蓝色标注，符合项目视觉规范。
- 含中文的行用中文字体，纯 ASCII 行用等宽字体，避免缺字变方框。
- 检查标记用矢量绘制，不依赖字体里是否含 ✓。

用法：
    python scripts/terminal_shot.py <spec.json> <out.png>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W = 1500
PAD = 44
GUTTER = 62          # 左侧数字标记列
LINE_H = 38
FONT_SIZE = 21
TITLE_SIZE = 31

BLUE = (31, 78, 121)
BLACK = (17, 17, 17)
BODY = (48, 48, 48)
GREY = (110, 110, 110)
LIGHT = (205, 205, 205)
WHITE = (255, 255, 255)
GREEN = (22, 120, 74)
RED = (192, 0, 0)

CN = r"C:\Windows\Fonts\msyh.ttc"
CN_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"
MONO = r"C:\Windows\Fonts\consola.ttf"
MONO_BOLD = r"C:\Windows\Fonts\consolab.ttf"

_CJK = set()


def has_cjk(s: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" or "\u3000" <= ch <= "\u303f"
               or "\uff00" <= ch <= "\uffef" for ch in s)


def load(path: str, size: int):
    try:
        return ImageFont.truetype(path, size, index=0)
    except OSError:
        return ImageFont.load_default()


def wrap(text: str, f, max_w: int) -> list[str]:
    if not text:
        return [""]
    out, cur = [], ""
    for ch in text:
        if f.getlength(cur + ch) > max_w and cur:
            out.append(cur)
            cur = ch
        else:
            cur += ch
    out.append(cur)
    return out


def check(d: ImageDraw.ImageDraw, x: int, y: int, color, size: int = 11) -> None:
    """矢量对勾，避免字体缺字。"""
    d.line([(x, y + size * 0.45), (x + size * 0.38, y + size * 0.85)],
           fill=color, width=2)
    d.line([(x + size * 0.38, y + size * 0.85), (x + size, y)],
           fill=color, width=2)


def render(spec: dict, out_path: Path) -> None:
    f_title = load(CN_BOLD, TITLE_SIZE)
    f_cn = load(CN, FONT_SIZE)
    f_cn_b = load(CN_BOLD, FONT_SIZE)
    f_mono = load(MONO, FONT_SIZE)
    f_mono_b = load(MONO_BOLD, FONT_SIZE)
    f_badge = load(CN_BOLD, 16)
    f_small = load(CN, 16)

    text_x = PAD + GUTTER
    max_w = W - PAD - text_x

    rows: list[dict] = []
    for blk in spec["blocks"]:
        kind = blk["type"]
        text = blk.get("text", "")
        if kind == "cmd":
            f = f_mono_b if not has_cjk(text) else f_cn_b
        elif kind in ("out", "dim"):
            f = f_mono if not has_cjk(text) else f_cn
        else:
            f = f_cn
        for i, seg in enumerate(wrap(text, f, max_w)):
            rows.append({"kind": kind, "text": seg, "font": f,
                         "mark": blk.get("mark") if i == 0 else None})

    head_h = 76
    H = head_h + PAD + len(rows) * LINE_H + PAD + 64
    img = Image.new("RGB", (W, H), WHITE)
    d = ImageDraw.Draw(img)

    d.text((PAD, 24), spec["title"], font=f_title, fill=BLACK)
    d.line([(PAD, head_h - 10), (W - PAD, head_h - 10)], fill=BLUE, width=2)

    y = head_h + PAD - 12
    for r in rows:
        kind, txt, f = r["kind"], r["text"], r["font"]
        if kind == "cmd":
            d.text((text_x - 18, y), "›", font=f_mono_b, fill=BLUE)
            d.text((text_x + 12, y), txt, font=f, fill=BLACK)
        elif kind == "out":
            d.text((text_x + 12, y), txt, font=f, fill=BODY)
        elif kind == "dim":
            d.text((text_x + 12, y), txt, font=f, fill=GREY)
        elif kind == "ok":
            check(d, text_x - 6, y + 9, GREEN)
            d.text((text_x + 20, y), txt, font=f, fill=GREEN)
        elif kind == "warn":
            d.rectangle([text_x - 8, y + 8, text_x - 2, y + 20], fill=RED)
            d.text((text_x + 16, y), txt, font=f, fill=RED)
        else:
            d.text((text_x + 12, y), txt, font=f, fill=BLACK)

        if r["mark"]:
            cx, cy, rad = PAD + 20, y + 13, 15
            d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=BLUE)
            tw = f_badge.getlength(r["mark"])
            d.text((cx - tw / 2, cy - 10), r["mark"], font=f_badge, fill=WHITE)
        y += LINE_H
        if r["mark"]:
            y += 16

    d.line([(PAD, H - 38), (W - PAD, H - 38)], fill=LIGHT, width=1)
    d.text((PAD, H - 30), "ExpoFlow · 真实终端输出（非示意图）", font=f_small, fill=GREY)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG", optimize=True)
    print(f"wrote {out_path} ({W}x{H})")


if __name__ == "__main__":
    spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    render(spec, Path(sys.argv[2]))