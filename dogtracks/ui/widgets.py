"""通用界面组件：面板、按钮、图标、进度条、导航栏、提示条、马赛克布局。"""

from __future__ import annotations

import math
from typing import Callable, List, Optional, Sequence

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle, Triangle
from kivy.metrics import dp, sp
from kivy.properties import (
    BooleanProperty,
    ListProperty,
    NumericProperty,
    ObjectProperty,
    StringProperty,
)
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.layout import Layout
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

from . import theme
from .avatar import draw_avatar
from .fonts import register_fonts


# ====================================================================== 基础


class ParaLabel(Label):
    """自动换行、高度随内容变化的标签。"""

    def __init__(self, **kwargs):
        kwargs.setdefault("halign", "left")
        kwargs.setdefault("valign", "top")
        kwargs.setdefault("font_size", theme.F_BODY)
        kwargs.setdefault("color", theme.hex_rgba(theme.TEXT))
        super().__init__(**kwargs)
        self.size_hint_y = None
        self.bind(width=self._sync, texture_size=self._sync)
        self._sync()

    def _sync(self, *_args):
        self.text_size = (max(1, self.width), None)
        self.height = self.texture_size[1]


def make_label(text: str, size: float = theme.F_BODY, color=theme.TEXT, bold: bool = False,
               halign: str = "left", valign: str = "middle", **kwargs) -> Label:
    kwargs.setdefault("font_size", size)
    kwargs.setdefault("bold", bold)
    kwargs.setdefault("halign", halign)
    kwargs.setdefault("valign", valign)
    kwargs.setdefault("color", theme.hex_rgba(color))
    kwargs.setdefault("markup", False)
    label = Label(text=text, **kwargs)
    label.bind(size=lambda w, *_: setattr(w, "text_size", (w.width, None)))
    return label


def make_para(text: str, size: float = theme.F_BODY, color=theme.TEXT, **kwargs) -> ParaLabel:
    kwargs.setdefault("font_size", size)
    kwargs.setdefault("color", theme.hex_rgba(color))
    return ParaLabel(text=text, **kwargs)


# ====================================================================== 图标


def paint_icon(canvas, name: str, cx: float, cy: float, size: float,
               color, width: float = 0.0) -> None:
    """在 canvas 上画一个线性图标（无外部图片依赖）。"""
    s = size / 2.0
    color = tuple(color)
    line_w = width or max(1.4, size * 0.11)

    def stroke(points, w=None, close=False, cap="round"):
        Color(*color)
        Line(points=points, width=w or line_w, cap=cap, joint="round", close=close)

    def fill(points):
        Color(*color)
        for i in range(0, len(points) - 4, 2):
            Triangle(points=points[i:i + 6])

    if name == "play":
        fill([cx - s * 0.42, cy - s * 0.62, cx - s * 0.42, cy + s * 0.62, cx + s * 0.68, cy])
    elif name == "stop":
        Color(*color)
        RoundedRectangle(pos=(cx - s * 0.5, cy - s * 0.5), size=(s, s), radius=[s * 0.18])
    elif name == "pause":
        Color(*color)
        RoundedRectangle(pos=(cx - s * 0.42, cy - s * 0.55), size=(s * 0.34, s * 1.1), radius=[s * 0.1])
        RoundedRectangle(pos=(cx + s * 0.08, cy - s * 0.55), size=(s * 0.34, s * 1.1), radius=[s * 0.1])
    elif name == "paw":
        Color(*color)
        Ellipse(pos=(cx - s * 0.34, cy - s * 0.5), size=(s * 0.68, s * 0.56))
        for dx, dy, rr in ((-0.46, 0.28, 0.17), (-0.17, 0.55, 0.17),
                           (0.17, 0.55, 0.17), (0.46, 0.28, 0.17)):
            Ellipse(pos=(cx + s * (dx - rr), cy + s * (dy - rr)), size=(s * 2 * rr, s * 2 * rr))
    elif name == "coin":
        Color(*color)
        Ellipse(pos=(cx - s * 0.78, cy - s * 0.78), size=(s * 1.56, s * 1.56))
        Color(0, 0, 0, 0.25)
        Ellipse(pos=(cx - s * 0.58, cy - s * 0.58), size=(s * 1.16, s * 1.16))
        Color(*color)
        Ellipse(pos=(cx - s * 0.52, cy - s * 0.52), size=(s * 1.04, s * 1.04))
        Color(0, 0, 0, 0.28)
        Line(points=[cx - s * 0.18, cy - s * 0.28, cx, cy + s * 0.18,
                     cx + s * 0.18, cy - s * 0.28], width=max(1.2, line_w * 0.9))
        Line(points=[cx, cy + s * 0.2, cx, cy + s * 0.42], width=max(1.0, line_w * 0.8))
    elif name == "drop":
        Color(*color)
        Ellipse(pos=(cx - s * 0.5, cy - s * 0.72), size=(s * 1.0, s * 1.05))
        Line(points=[cx, cy + s * 0.78, cx - s * 0.42, cy + s * 0.05], width=line_w,
             cap="round")
        Line(points=[cx, cy + s * 0.78, cx + s * 0.42, cy + s * 0.05], width=line_w,
             cap="round")
    elif name == "flag":
        stroke([cx - s * 0.55, cy - s * 0.8, cx - s * 0.55, cy + s * 0.75], line_w * 1.3)
        Color(*color)
        Line(points=[cx - s * 0.55, cy + s * 0.72, cx + s * 0.62, cy + s * 0.42,
                     cx - s * 0.55, cy + s * 0.1], width=line_w * 1.1, close=True)
    elif name == "home":
        stroke([cx - s * 0.72, cy - s * 0.05, cx, cy + s * 0.75, cx + s * 0.72, cy - s * 0.05])
        stroke([cx - s * 0.52, cy - s * 0.1, cx - s * 0.52, cy - s * 0.7,
                cx + s * 0.52, cy - s * 0.7, cx + s * 0.52, cy - s * 0.1])
    elif name == "map":
        stroke([cx - s * 0.78, cy - s * 0.55, cx - s * 0.26, cy - s * 0.75,
                cx + s * 0.26, cy - s * 0.45, cx + s * 0.78, cy - s * 0.65])
        stroke([cx - s * 0.78, cy - s * 0.55, cx - s * 0.78, cy + s * 0.6,
                cx - s * 0.26, cy + s * 0.8, cx + s * 0.26, cy + s * 0.5,
                cx + s * 0.78, cy + s * 0.7, cx + s * 0.78, cy - s * 0.65])
        stroke([cx - s * 0.26, cy + s * 0.8, cx - s * 0.26, cy - s * 0.75], line_w * 0.8)
        stroke([cx + s * 0.26, cy + s * 0.5, cx + s * 0.26, cy - s * 0.45], line_w * 0.8)
    elif name == "user":
        Color(*color)
        Line(circle=(cx, cy + s * 0.35, s * 0.36), width=line_w)
        stroke([cx - s * 0.62, cy - s * 0.72, cx - s * 0.62, cy - s * 0.3,
                cx - s * 0.2, cy - s * 0.05, cx + s * 0.2, cy - s * 0.05,
                cx + s * 0.62, cy - s * 0.3, cx + s * 0.62, cy - s * 0.72])
    elif name == "sword":
        stroke([cx - s * 0.6, cy - s * 0.6, cx + s * 0.6, cy + s * 0.6], line_w * 1.15)
        stroke([cx + s * 0.6, cy - s * 0.6, cx - s * 0.6, cy + s * 0.6], line_w * 1.15)
        stroke([cx - s * 0.62, cy + s * 0.15, cx - s * 0.15, cy + s * 0.62], line_w * 0.8)
        stroke([cx + s * 0.62, cy + s * 0.15, cx + s * 0.15, cy + s * 0.62], line_w * 0.8)
    elif name == "check":
        stroke([cx - s * 0.6, cy + s * 0.02, cx - s * 0.15, cy - s * 0.48,
                cx + s * 0.65, cy + s * 0.52], line_w * 1.2)
    elif name == "x":
        stroke([cx - s * 0.5, cy - s * 0.5, cx + s * 0.5, cy + s * 0.5], line_w * 1.1)
        stroke([cx + s * 0.5, cy - s * 0.5, cx - s * 0.5, cy + s * 0.5], line_w * 1.1)
    elif name == "arrow":
        stroke([cx - s * 0.65, cy, cx + s * 0.6, cy], line_w * 1.1)
        stroke([cx + s * 0.18, cy + s * 0.42, cx + s * 0.6, cy, cx + s * 0.18, cy - s * 0.42], line_w * 1.1)
    elif name == "plus":
        stroke([cx - s * 0.55, cy, cx + s * 0.55, cy])
        stroke([cx, cy - s * 0.55, cx, cy + s * 0.55])
    elif name == "minus":
        stroke([cx - s * 0.55, cy, cx + s * 0.55, cy])
    elif name == "refresh":
        Color(*color)
        Line(circle=(cx, cy, s * 0.62), width=line_w, angle_start=40, angle_end=330)
        fill([cx + s * 0.5, cy + s * 0.68, cx + s * 0.9, cy + s * 0.4, cx + s * 0.36, cy + s * 0.18])
    elif name == "clock":
        Color(*color)
        Line(circle=(cx, cy, s * 0.75), width=line_w)
        stroke([cx, cy, cx, cy + s * 0.42], line_w * 0.9)
        stroke([cx, cy, cx + s * 0.36, cy - s * 0.12], line_w * 0.9)
    elif name == "target":
        Color(*color)
        Line(circle=(cx, cy, s * 0.7), width=line_w * 0.9)
        Line(circle=(cx, cy, s * 0.32), width=line_w * 0.9)
        stroke([cx - s * 0.95, cy, cx - s * 0.55, cy], line_w * 0.8)
        stroke([cx + s * 0.55, cy, cx + s * 0.95, cy], line_w * 0.8)
        stroke([cx, cy - s * 0.95, cx, cy - s * 0.55], line_w * 0.8)
        stroke([cx, cy + s * 0.55, cx, cy + s * 0.95], line_w * 0.8)
    elif name == "bone":
        Color(*color)
        RoundedRectangle(pos=(cx - s * 0.5, cy - s * 0.16), size=(s, s * 0.32), radius=[s * 0.16])
        for dx, dy in ((-0.52, 0.18), (-0.52, -0.18), (0.52, 0.18), (0.52, -0.18)):
            Ellipse(pos=(cx + s * dx - s * 0.16, cy + s * dy - s * 0.16), size=(s * 0.32, s * 0.32))
    elif name == "sparkle":
        fill([cx, cy + s * 0.85, cx + s * 0.22, cy + s * 0.2, cx + s * 0.85, cy,
              cx + s * 0.22, cy - s * 0.2, cx, cy - s * 0.85,
              cx - s * 0.22, cy - s * 0.2, cx - s * 0.85, cy, cx - s * 0.22, cy + s * 0.2])
    elif name == "chevron":
        stroke([cx - s * 0.3, cy + s * 0.5, cx + s * 0.35, cy, cx - s * 0.3, cy - s * 0.5], line_w * 1.1)
    elif name == "edit":
        stroke([cx - s * 0.55, cy - s * 0.55, cx + s * 0.25, cy + s * 0.25], line_w * 1.1)
        stroke([cx - s * 0.62, cy - s * 0.62, cx - s * 0.3, cy - s * 0.55], line_w * 1.1)
        Color(*color)
        Line(points=[cx + s * 0.2, cy + s * 0.2, cx + s * 0.65, cy + s * 0.65,
                     cx + s * 0.5, cy + s * 0.8, cx + s * 0.05, cy + s * 0.35],
             width=line_w, close=True)
    elif name == "ruler":
        Color(*color)
        Line(rounded_rectangle=(cx - s * 0.8, cy - s * 0.28, s * 1.6, s * 0.56, s * 0.12), width=line_w * 0.8)
        for i in (-0.45, 0.0, 0.45):
            stroke([cx + s * i, cy - s * 0.28, cx + s * i, cy - s * 0.05], line_w * 0.7)


class IconWidget(Widget):
    name = StringProperty("")
    color = ListProperty(list(theme.hex_rgba(theme.TEXT)))
    icon_size = NumericProperty(0)
    stroke_width = NumericProperty(0)

    def __init__(self, name: str = "", color=theme.TEXT, icon_size: float = dp(22),
                 stroke_width: float = 0.0, **kwargs):
        super().__init__(**kwargs)
        self.name = name
        self.color = list(theme.hex_rgba(color)) if isinstance(color, str) else list(color)
        self.icon_size = icon_size
        self.stroke_width = stroke_width
        self.bind(pos=self._redraw, size=self._redraw, name=self._redraw,
                  color=self._redraw, icon_size=self._redraw, stroke_width=self._redraw)
        self._redraw()

    def _redraw(self, *_args):
        self.canvas.clear()
        size = self.icon_size or min(self.width, self.height)
        with self.canvas:
            paint_icon(self.canvas, self.name, self.pos[0] + self.size[0] / 2.0,
                       self.pos[1] + self.size[1] / 2.0, size, self.color, self.stroke_width)


# ====================================================================== 面板


class Panel(BoxLayout):
    bg = ListProperty(list(theme.hex_rgba(theme.SURFACE)))
    border = ListProperty(list(theme.hex_rgba(theme.BORDER_SOFT)))
    radius = ListProperty([theme.RADIUS])
    shadow = BooleanProperty(True)
    border_width = NumericProperty(1.0)

    def __init__(self, **kwargs):
        kwargs.setdefault("orientation", "vertical")
        kwargs.setdefault("padding", (dp(16), dp(14)))
        kwargs.setdefault("spacing", dp(8))
        radius = kwargs.get("radius", theme.RADIUS)
        if isinstance(radius, (int, float)):
            kwargs["radius"] = [radius]
        super().__init__(**kwargs)
        self.bind(pos=self._redraw, size=self._redraw, bg=self._redraw,
                  border=self._redraw, radius=self._redraw)
        self._redraw()

    def _redraw(self, *_args):
        self.canvas.before.clear()
        x, y = self.pos
        w, h = self.size
        radius = self.radius if isinstance(self.radius, (list, tuple)) else [self.radius]
        with self.canvas.before:
            if self.shadow:
                Color(0, 0, 0, 0.18)
                RoundedRectangle(pos=(x, y - dp(3)), size=(w, h), radius=radius)
                Color(0, 0, 0, 0.12)
                RoundedRectangle(pos=(x, y - dp(1.5)), size=(w, h), radius=radius)
            Color(*self.bg)
            RoundedRectangle(pos=(x, y), size=(w, h), radius=radius)
            if self.border[3] > 0:
                Color(*self.border)
                Line(rounded_rectangle=(x + 0.5, y + 0.5, w - 1, h - 1, radius[0]),
                     width=self.border_width)


class TapPanel(ButtonBehavior, Panel):
    """可点击的面板。"""

    callback = ObjectProperty(None, allownone=True)
    press_tint = NumericProperty(0.0)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(press_tint=self._redraw)
        self._redraw()

    def _redraw(self, *_args):
        super()._redraw()
        if self.press_tint > 0.01:
            with self.canvas.before:
                Color(1, 1, 1, 0.06 * self.press_tint)
                RoundedRectangle(pos=self.pos, size=self.size, radius=self.radius)

    def on_press(self):
        Animation(press_tint=1.0, d=0.06).start(self)

    def on_release(self):
        Animation(press_tint=0.0, d=0.18).start(self)
        if self.callback:
            self.callback(self)


class Divider(Widget):
    def __init__(self, color=theme.BORDER_SOFT, **kwargs):
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(1))
        super().__init__(**kwargs)
        self._color = list(theme.hex_rgba(color)) if isinstance(color, str) else list(color)
        self.bind(pos=self._redraw, size=self._redraw)
        self._redraw()

    def _redraw(self, *_args):
        self.canvas.clear()
        with self.canvas:
            Color(*self._color)
            Rectangle(pos=self.pos, size=self.size)


class DogAvatar(Widget):
    """狗头头像控件：颜色 + 随机长相。"""

    seed = NumericProperty(0)
    color_hex = StringProperty(theme.BLUE)
    ring = BooleanProperty(True)
    selected = BooleanProperty(False)
    tongue = BooleanProperty(True)
    inset = NumericProperty(0.96)

    def __init__(self, color_hex: str = theme.BLUE, seed: int = 0, **kwargs):
        super().__init__(**kwargs)
        self.color_hex = color_hex
        self.seed = int(seed)
        self.bind(pos=self._redraw, size=self._redraw, seed=self._redraw,
                  color_hex=self._redraw, ring=self._redraw, selected=self._redraw,
                  tongue=self._redraw, inset=self._redraw)
        self._redraw()

    def _redraw(self, *_args):
        self.canvas.clear()
        r = min(self.width, self.height) / 2.0 * self.inset
        if r <= 1:
            return
        with self.canvas:
            draw_avatar(self.canvas, self.pos[0] + self.size[0] / 2.0,
                        self.pos[1] + self.size[1] / 2.0, r, self.color_hex,
                        int(self.seed), bool(self.ring), bool(self.selected),
                        bool(self.tongue))


# ====================================================================== 按钮


class PillButton(ButtonBehavior, Widget):
    text = StringProperty("")
    icon = StringProperty("")
    fg = ListProperty(list(theme.hex_rgba(theme.TEXT)))
    bg = ListProperty(list(theme.hex_rgba(theme.AMBER)))
    border = ListProperty([0, 0, 0, 0])
    radius = NumericProperty(theme.RADIUS_SM)
    font_size = NumericProperty(theme.F_BODY)
    bold = BooleanProperty(True)
    callback = ObjectProperty(None, allownone=True)
    press_tint = NumericProperty(0.0)
    icon_size = NumericProperty(dp(19))
    compact = BooleanProperty(False)

    def __init__(self, text: str = "", icon: str = "", fg=theme.TEXT, bg=theme.AMBER,
                 callback: Optional[Callable] = None, font_size: float = theme.F_BODY,
                 bold: bool = True, radius: float = theme.RADIUS_SM, **kwargs):
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(54))
        super().__init__(**kwargs)
        self.text = text
        self.icon = icon
        self.fg = list(theme.hex_rgba(fg)) if isinstance(fg, str) else list(fg)
        self.bg = list(theme.hex_rgba(bg)) if isinstance(bg, str) else list(bg)
        self.callback = callback
        self.font_size = font_size
        self.bold = bold
        self.radius = radius
        self._label = Label(text=text, font_size=font_size, bold=bold, color=self.fg,
                            halign="center", valign="middle", markup=False)
        self._icon = IconWidget(name=icon, color=self.fg, icon_size=dp(19))
        self.add_widget(self._icon)
        self.add_widget(self._label)
        self.bind(pos=self._sync_all, size=self._sync_all, text=lambda *_: self._layout(),
                  font_size=lambda *_: self._layout(), icon=lambda *_: self._layout(),
                  fg=lambda *_: self._layout(), press_tint=self._redraw, bg=self._redraw)
        self._label.bind(texture_size=self._layout)
        self._redraw()
        self._layout()

    def _sync_all(self, *_args):
        self._layout()
        self._redraw()

    def _layout(self, *_args):
        if not hasattr(self, "_label"):
            return
        pad = dp(10)
        icon_w = dp(19) if self.icon else 0
        gap = dp(7) if self.icon else 0
        self._icon.color = list(self.fg)
        self._label.color = self.fg
        if self._label.text != self.text:
            self._label.text = self.text
        if self._label.font_size != self.font_size:
            self._label.font_size = self.font_size
        self._label.texture_update()
        tw, th = self._label.texture_size
        avail = max(dp(20), self.size[0] - 2 * pad)
        tw = min(tw, avail)
        total = icon_w + gap + tw
        cx = self.pos[0] + self.size[0] / 2.0
        cy = self.pos[1] + self.size[1] / 2.0
        start = cx - total / 2.0
        if self.icon:
            self._icon.size = (icon_w, icon_w)
            self._icon.pos = (start, cy - icon_w / 2.0)
            self._label.size = (tw, max(th, self.font_size * 1.4))
            self._label.pos = (start + icon_w + gap, cy - self._label.height / 2.0)
        else:
            self._icon.size = (0, 0)
            self._label.size = (tw, max(th, self.font_size * 1.4))
            self._label.pos = (cx - tw / 2.0, cy - self._label.height / 2.0)

    def _redraw(self, *_args):
        self.canvas.before.clear()
        tint = 0.0 if self.state != "down" else 0.12
        with self.canvas.before:
            Color(0, 0, 0, 0.2)
            RoundedRectangle(pos=(self.x, self.y - dp(2)), size=self.size, radius=[self.radius])
            base = self.bg
            Color(min(1, base[0] + tint), min(1, base[1] + tint), min(1, base[2] + tint), base[3])
            RoundedRectangle(pos=self.pos, size=self.size, radius=[self.radius])
            if self.border[3] > 0:
                Color(*self.border)
                Line(rounded_rectangle=(self.x + 0.5, self.y + 0.5, self.width - 1,
                                       self.height - 1, self.radius), width=1.2)

    def on_press(self):
        self._redraw()

    def on_release(self):
        self._redraw()
        if self.callback:
            self.callback(self)


class IconButton(ButtonBehavior, Widget):
    """圆形/圆角图标按钮。"""

    def __init__(self, icon: str = "plus", color=theme.TEXT, bg=theme.SURFACE_2,
                 callback: Optional[Callable] = None, size: float = dp(44),
                 radius: Optional[float] = None, border=None, icon_size: float = dp(20), **kwargs):
        super().__init__(**kwargs)
        self.callback = callback
        self.size_hint = (None, None)
        self.size = (size, size)
        self._bg = list(theme.hex_rgba(bg)) if isinstance(bg, str) else list(bg)
        self._border = list(theme.hex_rgba(border)) if isinstance(border, str) else (border or [0, 0, 0, 0])
        self._radius = radius if radius is not None else size / 2.0
        self._icon = IconWidget(name=icon, color=color, icon_size=icon_size)
        self.add_widget(self._icon)
        self.bind(pos=self._layout, size=self._layout, state=self._redraw)
        self._redraw()
        self._layout()

    def _layout(self, *_args):
        self._icon.size = self.size
        self._icon.pos = self.pos

    def _redraw(self, *_args):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(0, 0, 0, 0.22)
            RoundedRectangle(pos=(self.x, self.y - dp(2)), size=self.size, radius=[self._radius])
            Color(*self._bg)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[self._radius])
            if self._border[3] > 0:
                Color(*self._border)
                Line(rounded_rectangle=(self.x + 0.5, self.y + 0.5, self.width - 1,
                                       self.height - 1, self._radius), width=1.2)

    def on_release(self):
        if self.callback:
            self.callback(self)


class Chip(Widget):
    """小圆角标签：文本 + 可选圆点。"""

    def __init__(self, text: str = "", fg=theme.TEXT_DIM, bg=theme.SURFACE_2,
                 dot: Optional[str] = None, font_size: float = theme.F_SMALL, **kwargs):
        kwargs.setdefault("size_hint", (None, None))
        super().__init__(**kwargs)
        self._fg = list(theme.hex_rgba(fg)) if isinstance(fg, str) else list(fg)
        self._bg = list(theme.hex_rgba(bg)) if isinstance(bg, str) else list(bg)
        self._dot = theme.hex_rgba(dot) if dot else None
        self._label = Label(text=text, font_size=font_size, color=self._fg,
                            halign="center", valign="middle", bold=False)
        self.add_widget(self._label)
        self.bind(pos=self._layout, size=self._layout)
        self._measure()

    def _measure(self):
        self._label.texture_update()
        tw, th = self._label.texture_size
        dot_w = dp(10) if self._dot else 0
        self.width = tw + dp(18) + dot_w
        self.height = dp(26)
        self._layout()

    def set_text(self, text: str):
        self._label.text = text
        self._measure()

    def _layout(self, *_args):
        pad = dp(9)
        dot_w = dp(10) if self._dot else 0
        self._label.size = (max(1, self.width - 2 * pad), self.height)
        self._label.pos = (self.x + pad + dot_w, self.y)
        self._redraw()

    def _redraw(self):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*self._bg)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[self.height / 2.0])
            if self._dot:
                Color(*self._dot)
                Ellipse(pos=(self.pos[0] + dp(9), self.pos[1] + self.size[1] / 2 - dp(3)),
                        size=(dp(6), dp(6)))


# ====================================================================== 进度


class MeterBar(Widget):
    value = NumericProperty(0.0)
    track_color = ListProperty(list(theme.hex_rgba(theme.SURFACE_3)))
    bar_color = ListProperty(list(theme.hex_rgba(theme.AMBER)))

    def __init__(self, value: float = 0.0, bar_color=theme.AMBER, height: float = dp(8), **kwargs):
        kwargs.setdefault("size_hint_y", None)
        super().__init__(**kwargs)
        self.height = height
        self.value = value
        if isinstance(bar_color, str):
            self.bar_color = list(theme.hex_rgba(bar_color))
        self.bind(pos=self._redraw, size=self._redraw, value=self._redraw,
                  bar_color=self._redraw)
        self._redraw()

    def _redraw(self, *_args):
        self.canvas.clear()
        r = self.height / 2.0
        with self.canvas:
            Color(*self.track_color)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[r])
            w = max(0.0, min(1.0, self.value)) * self.width
            if w > 0.5:
                Color(*self.bar_color)
                RoundedRectangle(pos=self.pos, size=(max(w, self.height), self.height), radius=[r])


class RingGauge(Widget):
    """环形进度，中心可放数字。"""

    value = NumericProperty(0.0)
    track_color = ListProperty(list(theme.hex_rgba(theme.SURFACE_3)))
    bar_color = ListProperty(list(theme.hex_rgba(theme.AQUA)))
    thickness = NumericProperty(dp(7))

    def __init__(self, value: float = 0.0, bar_color=theme.AQUA, thickness: float = dp(7), **kwargs):
        super().__init__(**kwargs)
        self.value = value
        self.thickness = thickness
        if isinstance(bar_color, str):
            self.bar_color = list(theme.hex_rgba(bar_color))
        self.bind(pos=self._redraw, size=self._redraw, value=self._redraw,
                  bar_color=self._redraw, thickness=self._redraw)
        self._redraw()

    def _redraw(self, *_args):
        self.canvas.clear()
        radius = min(self.size) / 2.0 - self.thickness / 2.0
        if radius <= 0:
            return
        cx = self.pos[0] + self.size[0] / 2.0
        cy = self.pos[1] + self.size[1] / 2.0
        with self.canvas:
            Color(*self.track_color)
            Line(circle=(cx, cy, radius), width=self.thickness)
            value = max(0.0, min(1.0, self.value))
            if value > 0.001:
                Color(*self.bar_color)
                Line(circle=(cx, cy, radius), width=self.thickness,
                     angle_start=90, angle_end=90 - 360 * value, cap="round")


# ====================================================================== 布局


class MosaicLayout(Layout):
    """错落排布的大图标网格：每列按自己的高度因子分配，正好铺满整个区域。"""

    columns = NumericProperty(3)
    gap = NumericProperty(dp(12))

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.fbind("pos", self._trigger_layout)
        self.fbind("size", self._trigger_layout)
        self.fbind("gap", self._trigger_layout)
        self.fbind("columns", self._trigger_layout)

    def do_layout(self, *largs):
        self._relayout()

    def on_size(self, *args):
        if self._trigger_layout:
            self._trigger_layout()

    def on_pos(self, *args):
        if self._trigger_layout:
            self._trigger_layout()

    def add_widget(self, widget, *args, **kwargs):
        super().add_widget(widget, *args, **kwargs)
        widget.size_hint = (None, None)
        self._trigger_layout()

    def remove_widget(self, widget):
        super().remove_widget(widget)
        self._trigger_layout()

    def _relayout(self, *_args):
        if self.width <= 1 or self.height <= 1:
            return
        children = list(reversed(self.children))
        if not children:
            return
        cols = max(1, int(self.columns))
        gap = self.gap
        col_w = (self.width - gap * (cols - 1)) / cols
        buckets: List[List[Widget]] = [[] for _ in range(cols)]
        for i, child in enumerate(children):
            buckets[i % cols].append(child)
        for col_index, bucket in enumerate(buckets):
            if not bucket:
                continue
            factors = [max(0.55, float(getattr(c, "height_factor", 1.0))) for c in bucket]
            total_gap = gap * (len(bucket) - 1)
            unit = (self.height - total_gap) / sum(factors)
            x = self.x + col_index * (col_w + gap)
            y = self.top
            for child, factor in zip(bucket, factors):
                h = max(dp(40), unit * factor)
                child.size_hint = (None, None)
                child.size = (col_w, h)
                child.pos = (x, y - h)
                y -= h + gap


class EvenGrid(Layout):
    """等高等宽的网格，用来在人数较少时把卡片铺满一屏。"""

    columns = NumericProperty(2)
    gap = NumericProperty(dp(10))

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.fbind("pos", self._trigger_layout)
        self.fbind("size", self._trigger_layout)
        self.fbind("gap", self._trigger_layout)
        self.fbind("columns", self._trigger_layout)

    def do_layout(self, *largs):
        if self.width <= 1 or self.height <= 1:
            return
        children = list(reversed(self.children))
        if not children:
            return
        cols = max(1, int(self.columns))
        rows = max(1, (len(children) + cols - 1) // cols)
        gap = self.gap
        cw = (self.width - gap * (cols - 1)) / cols
        ch = (self.height - gap * (rows - 1)) / rows
        for index, child in enumerate(children):
            col = index % cols
            row = index // cols
            child.size_hint = (None, None)
            child.size = (cw, ch)
            child.pos = (self.x + col * (cw + gap),
                         self.top - (row + 1) * ch - row * gap)

    def on_size(self, *args):
        if self._trigger_layout:
            self._trigger_layout()

    def on_pos(self, *args):
        if self._trigger_layout:
            self._trigger_layout()

    def add_widget(self, widget, *args, **kwargs):
        super().add_widget(widget, *args, **kwargs)
        widget.size_hint = (None, None)
        self._trigger_layout()

    def remove_widget(self, widget):
        super().remove_widget(widget)
        self._trigger_layout()


class Spacer(Widget):
    def __init__(self, height: float = dp(8), **kwargs):
        kwargs.setdefault("size_hint_y", None)
        super().__init__(**kwargs)
        self.height = height


# ====================================================================== 导航


class NavButton(ButtonBehavior, FloatLayout):
    active = BooleanProperty(False)
    icon = StringProperty("")
    text = StringProperty("")
    callback = ObjectProperty(None, allownone=True)

    def __init__(self, icon: str, text: str, callback=None, **kwargs):
        super().__init__(**kwargs)
        self.icon = icon
        self.text = text
        self.callback = callback
        self._icon = IconWidget(name=icon, color=theme.TEXT_MUTED, icon_size=dp(23))
        self._label = Label(text=text, font_size=theme.F_TINY, color=theme.hex_rgba(theme.TEXT_MUTED),
                            halign="center", valign="middle")
        self.add_widget(self._icon)
        self.add_widget(self._label)
        self.bind(pos=self._layout, size=self._layout, active=self._apply)
        self._apply()
        self._layout()

    def _layout(self, *_args):
        cy = self.pos[1] + self.size[1] / 2.0
        self._icon.size = (self.width, dp(26))
        self._icon.pos = (self.x, cy + dp(2))
        self._label.size = (self.width, dp(14))
        self._label.pos = (self.x, cy - dp(18))

    def _apply(self, *_args):
        color = theme.AMBER if self.active else theme.TEXT_MUTED
        self._icon.color = list(theme.hex_rgba(color))
        self._label.color = theme.hex_rgba(color)
        self._label.bold = self.active

    def on_release(self):
        if self.callback:
            self.callback(self)


class NavBar(FloatLayout):
    def __init__(self, tabs: Sequence[tuple], on_select: Callable[[str], None], **kwargs):
        kwargs.setdefault("size_hint_y", None)
        super().__init__(**kwargs)
        self.height = theme.NAV_H
        self.buttons = {}
        self._on_select = on_select
        for key, icon, text in tabs:
            btn = NavButton(icon=icon, text=text, callback=lambda w, k=key: self.select(k))
            btn.size_hint = (1 / len(tabs), 1)
            btn.pos_hint = {"x": len(self.buttons) / len(tabs)}
            self.buttons[key] = btn
            self.add_widget(btn)
        self.bind(pos=self._redraw, size=self._redraw)
        self._redraw()

    def select(self, key: str, notify: bool = True):
        for k, btn in self.buttons.items():
            btn.active = (k == key)
        if notify:
            self._on_select(key)

    def _redraw(self, *_args):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*theme.hex_rgba(theme.BG_SOFT, 0.97))
            Rectangle(pos=self.pos, size=self.size)
            Color(*theme.hex_rgba(theme.BORDER_SOFT))
            Line(points=[self.x, self.top, self.right, self.top], width=1)


# ====================================================================== 提示条


class Toast(Widget):
    def __init__(self, text: str, kind: str = "info", **kwargs):
        kwargs.setdefault("size_hint", (None, None))
        super().__init__(**kwargs)
        palette = {
            "success": (theme.GREEN, "check"),
            "warn": (theme.AMBER, "flag"),
            "error": (theme.RED, "x"),
            "challenge": (theme.RED, "sword"),
            "achievement": (theme.PURPLE, "sparkle"),
            "levelup": (theme.AMBER, "sparkle"),
            "urine": (theme.AQUA, "drop"),
            "welcome": (theme.AMBER, "paw"),
            "info": (theme.BLUE, "paw"),
        }
        color, icon = palette.get(kind, palette["info"])
        self.height = dp(46)
        self.width = dp(280)
        self.opacity = 0.0
        self._icon = IconWidget(name=icon, color=color, icon_size=dp(19))
        self._label = Label(text=text, font_size=theme.F_SMALL, color=theme.hex_rgba(theme.TEXT),
                            halign="left", valign="middle")
        self.add_widget(self._icon)
        self.add_widget(self._label)
        self._accent = theme.hex_rgba(color)
        self.bind(pos=self._layout, size=self._layout)
        self._measure()

    def _measure(self):
        self._label.texture_update()
        tw = self._label.texture_size[0]
        self.width = min(dp(330), tw + dp(58))
        self._layout()

    def _layout(self, *_args):
        cy = self.pos[1] + self.size[1] / 2.0
        self._icon.size = (dp(19), dp(19))
        self._icon.pos = (self.x + dp(14), cy - dp(9.5))
        self._label.size = (self.width - dp(44), self.height)
        self._label.pos = (self.x + dp(40), self.y)
        self._redraw()

    def _redraw(self):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(0, 0, 0, 0.25)
            RoundedRectangle(pos=(self.x, self.y - dp(2)), size=self.size, radius=[self.height / 2])
            Color(*theme.hex_rgba(theme.SURFACE_2, 0.98))
            RoundedRectangle(pos=self.pos, size=self.size, radius=[self.height / 2])
            Color(*self._accent)
            RoundedRectangle(pos=(self.x, self.y), size=(dp(4), self.height), radius=[dp(2)])


class ToastLayer(FloatLayout):
    bottom_offset = NumericProperty(dp(84))

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.size_hint = (1, 1)
        self._toasts: List[Toast] = []
        self.bind(pos=lambda *_: self._restack(), size=lambda *_: self._restack(),
                  bottom_offset=lambda *_: self._restack())

    def push(self, text: str, kind: str = "info") -> Toast:
        toast = Toast(text, kind)
        self.add_widget(toast)
        toast.pos = (self.center_x - toast.width / 2, self.bottom_offset - toast.height)
        self._toasts.append(toast)
        self._restack()
        Animation(opacity=1.0, d=0.18).start(toast)
        Clock.schedule_once(lambda _dt: self._dismiss(toast), 2.8)
        return toast

    def _dismiss(self, toast: Toast):
        if toast not in self._toasts:
            return
        self._toasts.remove(toast)
        anim = Animation(opacity=0.0, d=0.2)
        anim.bind(on_complete=lambda *_: self.remove_widget(toast))
        anim.start(toast)
        self._restack()

    def _restack(self):
        y = self.bottom_offset
        center_x = self.pos[0] + self.size[0] / 2.0
        for toast in reversed(self._toasts):
            Animation(x=center_x - toast.width / 2, y=y, d=0.18).start(toast)
            y += toast.height + dp(8)


# ====================================================================== 输入


class TextField(TextInput):
    def __init__(self, **kwargs):
        kwargs.setdefault("multiline", False)
        kwargs.setdefault("font_size", theme.F_BODY)
        kwargs.setdefault("padding", (dp(14), dp(12)))
        kwargs.setdefault("background_normal", "")
        kwargs.setdefault("background_active", "")
        kwargs.setdefault("background_color", (0, 0, 0, 0))
        kwargs.setdefault("foreground_color", theme.hex_rgba(theme.TEXT))
        kwargs.setdefault("cursor_color", theme.hex_rgba(theme.AMBER))
        kwargs.setdefault("hint_text_color", theme.hex_rgba(theme.TEXT_MUTED))
        kwargs.setdefault("selection_color", theme.hex_rgba(theme.AMBER, 0.3))
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(50))
        super().__init__(**kwargs)
        self.bind(pos=self._redraw, size=self._redraw, focus=self._redraw)
        self._redraw()

    def _redraw(self, *_args):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*theme.hex_rgba(theme.SURFACE_2))
            RoundedRectangle(pos=self.pos, size=self.size, radius=[theme.RADIUS_SM])
            Color(*theme.hex_rgba(theme.AMBER if self.focus else theme.BORDER))
            Line(rounded_rectangle=(self.x + 0.5, self.y + 0.5, self.width - 1,
                                   self.height - 1, theme.RADIUS_SM), width=1.2)
