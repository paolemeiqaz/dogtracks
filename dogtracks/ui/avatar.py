"""狗狗头像：用矢量图形画一只随机的、独一无二的小狗。

同一个 seed 永远画出同一只狗，所以列表、地图、决斗页里是同一张脸。
"""

from __future__ import annotations

import random
from typing import Tuple

from kivy.graphics import Color, Ellipse, Line, Triangle

from .theme import hex_rgba, rgba

#: 脸的底色：奶油、浅棕、灰白、焦糖……
FACE_COLORS = ("#F6E3C4", "#EFD3A8", "#E7C193", "#F7F0E4", "#DCC6AE", "#E9B884")
PINK = "#FF9FB2"


def shade(color: str, factor: float) -> Tuple[float, float, float, float]:
    """factor < 1 变暗，> 1 变亮。返回 rgba 元组。"""
    r, g, b, a = hex_rgba(color)
    return (min(1.0, r * factor), min(1.0, g * factor), min(1.0, b * factor), a)


def _ellipse(canvas, cx: float, cy: float, w: float, h: float, color, angle: float = 0.0):
    Color(*color)
    Ellipse(pos=(cx - w / 2.0, cy - h / 2.0), size=(w, h), angle=angle, segments=28)


def _arc(cx: float, cy: float, rx: float, ry: float, a0: float, a1: float, n: int = 9):
    import math

    return [cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / (n - 1)))
            for i in range(n)], [cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / (n - 1)))
                                 for i in range(n)]


def _line(canvas, pts, color, width: float, cap: str = "round"):
    Color(*color)
    Line(points=pts, width=width, cap=cap, joint="round")


def draw_dog_face(canvas, cx: float, cy: float, r: float, seed: int,
                  scale: float = 1.0, tongue: bool = True) -> None:
    """在 (cx, cy) 画一张半径约 r 的狗脸（不画外圈背景）。"""
    rng = random.Random(seed)
    face = rng.choice(FACE_COLORS)
    face_rgb = hex_rgba(face)
    ear_color = shade(face, 0.66)
    dark = (0.16, 0.11, 0.09, 0.92)
    style = rng.choice(("floppy", "floppy", "pointy", "round"))
    mood = rng.choice(("happy", "normal", "normal", "sleepy"))

    # 耳朵（画在头后面）
    if style == "floppy":
        _ellipse(canvas, cx - r * 0.56, cy + r * 0.18, r * 0.46, r * 0.82, ear_color, angle=18)
        _ellipse(canvas, cx + r * 0.56, cy + r * 0.18, r * 0.46, r * 0.82, ear_color, angle=-18)
    elif style == "pointy":
        Color(*ear_color)
        Triangle(points=[cx - r * 0.66, cy + r * 0.42,
                         cx - r * 0.12, cy + r * 0.84,
                         cx - r * 0.18, cy + r * 0.1])
        Triangle(points=[cx + r * 0.66, cy + r * 0.42,
                         cx + r * 0.12, cy + r * 0.84,
                         cx + r * 0.18, cy + r * 0.1])
    else:
        _ellipse(canvas, cx - r * 0.5, cy + r * 0.46, r * 0.4, r * 0.38, ear_color)
        _ellipse(canvas, cx + r * 0.5, cy + r * 0.46, r * 0.4, r * 0.38, ear_color)

    # 头
    _ellipse(canvas, cx, cy - r * 0.04, r * 1.3, r * 1.2, face_rgb)

    # 花纹
    if rng.random() < 0.5:
        Color(*shade(face, 0.8))
        Ellipse(pos=(cx - r * 0.36, cy + r * 0.0), size=(r * 0.36, r * 0.32),
                angle=rng.choice((-18, 14, 0)))

    # 嘴部
    _ellipse(canvas, cx, cy - r * 0.3, r * 0.7, r * 0.5, shade(face, 1.07))
    # 鼻子
    _ellipse(canvas, cx, cy - r * 0.13, r * 0.21, r * 0.17, dark)

    # 嘴巴：一个让人想摸摸头的 "w" 形微笑
    mw = max(1.0, r * 0.032)
    _line(canvas, [cx - r * 0.24, cy - r * 0.2, cx - r * 0.12, cy - r * 0.32,
                   cx, cy - r * 0.23, cx + r * 0.12, cy - r * 0.32,
                   cx + r * 0.24, cy - r * 0.2], dark, mw)
    if tongue and rng.random() < 0.7:
        _ellipse(canvas, cx + r * 0.02, cy - r * 0.38, r * 0.13, r * 0.11, rgba(PINK, 0.92))

    # 眼睛
    eye_dx = r * (0.22 if rng.random() < 0.5 else 0.26)
    eye_y = cy + r * 0.08
    eye_r = r * 0.082
    if mood == "happy":
        for sx in (-1, 1):
            Color(*dark)
            xs, ys = _arc(cx + sx * eye_dx, eye_y - r * 0.02, r * 0.1, r * 0.1, 200, 340)
            pts = [v for pair in zip(xs, ys) for v in pair]
            Line(points=pts, width=max(1.2, r * 0.04), cap="round")
    elif mood == "sleepy":
        for sx in (-1, 1):
            _line(canvas, [cx + sx * eye_dx - r * 0.1, eye_y,
                           cx + sx * eye_dx + r * 0.1, eye_y], dark, max(1.2, r * 0.038))
            _line(canvas, [cx + sx * eye_dx - r * 0.09, eye_y + r * 0.07,
                           cx + sx * eye_dx + r * 0.09, eye_y + r * 0.07],
                  shade(face, 0.55), max(1.0, r * 0.03))
    else:
        for sx in (-1, 1):
            _ellipse(canvas, cx + sx * eye_dx, eye_y, eye_r * 2, eye_r * 2.1, dark)
            Color(1, 1, 1, 0.85)
            Ellipse(pos=(cx + sx * eye_dx - eye_r * 0.55, eye_y + eye_r * 0.2),
                    size=(eye_r * 0.55, eye_r * 0.55))

    # 眉毛（只画一点点，显得机灵）
    if rng.random() < 0.7:
        brow_y = cy + r * 0.32
        _line(canvas, [cx - eye_dx - r * 0.09, brow_y - r * 0.03,
                       cx - eye_dx + r * 0.07, brow_y + r * 0.01],
              shade(face, 0.55), max(1.0, r * 0.028))
        _line(canvas, [cx + eye_dx - r * 0.07, brow_y + r * 0.01,
                       cx + eye_dx + r * 0.09, brow_y - r * 0.03],
              shade(face, 0.55), max(1.0, r * 0.028))

    # 腮红
    for sx in (-1, 1):
        Color(*rgba(PINK, 0.24))
        Ellipse(pos=(cx + sx * r * 0.42 - r * 0.1, cy - r * 0.26), size=(r * 0.2, r * 0.12))


def draw_avatar(canvas, cx: float, cy: float, r: float, color_hex: str, seed: int,
                ring: bool = True, selected: bool = False, tongue: bool = True) -> None:
    """彩色圆形头像：领地色底 + 狗脸 + 描边。"""
    Color(*shade(color_hex, 0.62))
    Ellipse(pos=(cx - r, cy - r), size=(r * 2, r * 2))
    Color(*rgba(color_hex, 0.30))
    Ellipse(pos=(cx - r * 0.86, cy - r * 0.86), size=(r * 1.72, r * 1.72))
    draw_dog_face(canvas, cx, cy - r * 0.02, r * 0.72, seed, tongue=tongue)
    if ring:
        Color(*rgba(color_hex, 0.95 if selected else 0.55))
        Line(circle=(cx, cy, r - 1.0), width=2.0)
    if selected:
        Color(*rgba("#FFFFFF", 0.9))
        Line(circle=(cx, cy, r + 1.0), width=1.2)
