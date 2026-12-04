# -*- coding: utf-8 -*-
"""统一排版常量与工具（Word / Excel / PPT 共用）。

配色固定：白（主）、黑、蓝（辅），红仅风险。
"""
from __future__ import annotations

import platform
from typing import Any

from . import paths as core

WHITE = "FFFFFF"
BLACK = "111111"
BLUE = "1F4E79"
BLUE_MID = "2E75B6"
BLUE_LIGHT = "8FAADC"
GREY = "595959"
GREY_LIGHT = "BFBFBF"
GREY_BG = "F2F2F2"
RED = "C00000"

FONT_CN = "Microsoft YaHei"
FONT_EN = "Arial"

PALETTE = [BLUE, BLUE_MID, BLUE_LIGHT, GREY_LIGHT, GREY]


# 跨平台中文字体回退链（按平台首选排序）
FONT_CHAIN = {
    "Windows": ["Microsoft YaHei", "SimHei", "SimSun", "Noto Sans CJK SC"],
    "Darwin": ["PingFang SC", "Heiti SC", "Songti SC", "Noto Sans CJK SC"],
    "Linux": ["Noto Sans CJK SC", "WenQuanYi Zen Hei", "SimHei", "Microsoft YaHei"],
}

# 常见开源/免费替代字体（避免依赖微软字体）
OPEN_FONTS = ["Noto Sans CJK SC", "Source Han Sans SC", "WenQuanYi Zen Hei"]


def _system() -> str:
    return platform.system()


def font_chain() -> list[str]:
    """返回本平台的中文字体候选链。"""
    return list(FONT_CHAIN.get(_system(), FONT_CHAIN["Linux"]))


def pick_cn_font(preferred: str | None = None) -> str:
    """选一个实际可用的中文字体名。

    不检测字体是否安装（各渲染器检测方式不同），
    而是返回候选链首位，并把完整链交给渲染器做回退。
    """
    if preferred:
        return preferred
    cfg = core.conf("branding.font_cn", None)
    if cfg:
        return cfg
    return font_chain()[0]


def brand() -> dict:
    b = core.conf("branding", {})
    cn = pick_cn_font()
    return {
        "primary": (b.get("primary", WHITE) or WHITE).lstrip("#"),
        "secondary": (b.get("secondary", BLACK) or BLACK).lstrip("#"),
        "accent": (b.get("accent", BLUE) or BLUE).lstrip("#"),
        "risk": (b.get("risk", RED) or RED).lstrip("#"),
        # 兼容旧代码：FONT_CN 常量已被动态值取代
        "font_cn": cn,
        "font_en": b.get("font_en", FONT_EN),
        "font_chain": font_chain(),
        "palette": [c.lstrip("#") for c in b.get("palette_order", PALETTE)],
    }


def fmt_num(value: Any, digits: int = 1, dash: str = "—") -> str:
    if value is None or value == "":
        return dash
    try:
        v = float(value)
    except (TypeError, ValueError):
        return str(value)
    if v != v:  # NaN
        return dash
    return f"{v:,.{digits}f}"


def fmt_pct(value: Any, digits: int = 1, dash: str = "—") -> str:
    if value is None or value == "":
        return dash
    try:
        return f"{float(value) * 100:,.{digits}f}%"
    except (TypeError, ValueError):
        return dash


def fmt_money(value: Any, dash: str = "—") -> str:
    if value is None or value == "":
        return dash
    try:
        return f"{float(value):,.0f}"
    except (TypeError, ValueError):
        return dash


CATEGORY_LABEL = {
    "official_statistics": "官方统计",
    "enterprise_disclosure": "企业公开披露",
    "third_party_research": "第三方研究",
    "user_provided": "用户提供",
    "model_estimate": "模型预测",
    "unverified": "未验证信息",
}

STATUS_LABEL = {
    "unverified": "未验证",
    "single_source": "单一来源",
    "cross_verified": "已交叉验证",
    "official_confirmed": "官方确认",
    "conflicted": "来源冲突",
}

FRESHNESS_LABEL = {
    "fresh": "有效",
    "aging": "偏旧",
    "stale": "过期",
    "unknown": "未标注",
}

SIM_BANNER = "【模拟测试数据｜非真实项目】"
