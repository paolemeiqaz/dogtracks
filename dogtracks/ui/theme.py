"""视觉设计系统：配色、字号、圆角、间距。

整体是"夜里遛狗"的深色基调：背景接近墨蓝，卡片比背景亮一档，
六种领地色在深色上都足够跳，方便在地图上区分不同狗狗的地盘。
"""

from __future__ import annotations

from typing import Tuple

from kivy.metrics import dp, sp

# ------------------------------------------------------------------ 基础色
BG = "#070B0E"
BG_SOFT = "#0B1217"
SURFACE = "#111B21"
SURFACE_2 = "#16232B"
SURFACE_3 = "#1C2C35"
BORDER = "#233843"
BORDER_SOFT = "#1A2A33"

TEXT = "#F2F7F8"
TEXT_DIM = "#9DAFBA"
TEXT_MUTED = "#6D818D"

AMBER = "#FFC24B"
AMBER_DARK = "#E9A21D"
AQUA = "#4CE0C0"
AQUA_DARK = "#22B394"
RED = "#FF6B6B"
BLUE = "#6FA8FF"
PURPLE = "#B58CFF"
GREEN = "#67D98C"

SHADOW = (0.0, 0.0, 0.0, 0.35)

#: 三原色 + 三间色（领地里唯一允许的六种颜色）
TERRITORY_COLORS = {
    "red": ("红", "#FF5A5F", "三原色"),
    "yellow": ("黄", "#FFC93C", "三原色"),
    "blue": ("蓝", "#4D8DFF", "三原色"),
    "orange": ("橙", "#FF9A3C", "三间色"),
    "green": ("绿", "#3FD98C", "三间色"),
    "purple": ("紫", "#A96BFF", "三间色"),
}
COLOR_ORDER = ("red", "yellow", "blue", "orange", "green", "purple")

# ------------------------------------------------------------------ 字号
F_TITLE = sp(25)
F_H1 = sp(20)
F_H2 = sp(16)
F_BODY = sp(14)
F_SMALL = sp(12)
F_TINY = sp(10.5)

# ------------------------------------------------------------------ 几何
PAD = dp(18)
GAP = dp(12)
RADIUS = dp(22)
RADIUS_SM = dp(14)
RADIUS_LG = dp(28)
NAV_H = dp(72)
TOUCH_MIN = dp(44)


def hex_rgba(value: str, alpha: float = 1.0) -> Tuple[float, float, float, float]:
    """'#RRGGBB' -> (r, g, b, a)。"""
    value = value.lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    r = int(value[0:2], 16) / 255.0
    g = int(value[2:4], 16) / 255.0
    b = int(value[4:6], 16) / 255.0
    return (r, g, b, alpha)


def rgba(value: str, alpha: float = 1.0) -> Tuple[float, float, float, float]:
    return hex_rgba(value, alpha)


def mix(a: str, b: str, t: float) -> Tuple[float, float, float, float]:
    """在两个颜色之间插值，t=0 取 a，t=1 取 b。"""
    ca, cb = hex_rgba(a), hex_rgba(b)
    t = max(0.0, min(1.0, t))
    return tuple(ca[i] + (cb[i] - ca[i]) * t for i in range(3)) + (1.0,)


def color_of(color_id: str) -> str:
    return TERRITORY_COLORS.get(color_id, TERRITORY_COLORS["blue"])[1]


def color_name(color_id: str) -> str:
    return TERRITORY_COLORS.get(color_id, ("蓝",))[0]


def color_kind(color_id: str) -> str:
    meta = TERRITORY_COLORS.get(color_id)
    return meta[2] if meta else ""


def font_path() -> str:
    from .fonts import FONT_REGULAR

    return FONT_REGULAR
