"""跨页面复用的小组件：狗狗瓷砖、数据卡、被挑战横幅、列表行。"""

from __future__ import annotations

from typing import Callable, Optional

from kivy.graphics import Color, Ellipse, Line, RoundedRectangle
from kivy.metrics import dp
from kivy.properties import ListProperty, NumericProperty, ObjectProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget

from . import theme
from .widgets import (
    Chip,
    DogAvatar,
    IconWidget,
    Panel,
    PillButton,
    TapPanel,
    make_label,
    paint_icon,
)
from ..models import NearbyDog
from ..geometry import fmt_distance


class ValuePill(Widget):
    """图标 + 数字的小胶囊（硬币、尿意值）。"""

    def __init__(self, icon: str, text: str, color: str = theme.AMBER, **kwargs):
        kwargs.setdefault("size_hint", (None, None))
        super().__init__(**kwargs)
        self._color = color
        self._icon = IconWidget(name=icon, color=color, icon_size=dp(14))
        self._label = make_label(text, theme.F_TINY, color, bold=True, halign="center")
        self.add_widget(self._icon)
        self.add_widget(self._label)
        self.bind(pos=self._layout, size=self._layout)
        self._measure()

    def _measure(self):
        self._label.texture_update()
        tw = self._label.texture_size[0]
        self.width = max(dp(48), tw + dp(34))
        self.height = dp(25)
        self._layout()

    def set_text(self, text: str):
        self._label.text = text
        self._measure()

    def _layout(self, *_args):
        cy = self.pos[1] + self.size[1] / 2.0
        self._icon.size = (dp(14), dp(14))
        self._icon.pos = (self.x + dp(8), cy - dp(7))
        self._label.size = (max(1, self.width - dp(28)), self.height)
        self._label.pos = (self.x + dp(25), self.y)
        self._redraw()

    def _redraw(self):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*theme.hex_rgba(self._color, 0.13))
            RoundedRectangle(pos=self.pos, size=self.size, radius=[self.height / 2.0])
            Color(*theme.hex_rgba(self._color, 0.30))
            Line(rounded_rectangle=(self.x + 0.5, self.y + 0.5, self.width - 1,
                                   self.height - 1, self.height / 2.0), width=1)


class EmptyTile(Panel):
    """附近没人时占位的卡片，避免首页出现大片空白。"""

    def __init__(self, title: str, subtitle: str = "", icon: str = "paw",
                 action_text: str = "", on_action: Optional[Callable] = None, **kwargs):
        super().__init__(orientation="vertical", padding=(dp(14), dp(16)), spacing=dp(6),
                         bg=theme.hex_rgba(theme.SURFACE, 0.7),
                         border=theme.hex_rgba(theme.BORDER_SOFT),
                         radius=theme.RADIUS, **kwargs)
        top = Widget(size_hint_y=1)
        self.add_widget(top)
        icon_widget = IconWidget(name=icon, color=theme.TEXT_MUTED, icon_size=dp(34),
                                 size_hint=(None, None), size=(dp(34), dp(34)))
        icon_widget.pos_hint = {"center_x": 0.5}
        self.add_widget(icon_widget)
        title_label = make_label(title, theme.F_BODY, theme.TEXT_DIM, bold=True,
                                 halign="center")
        title_label.size_hint_y = None
        title_label.height = dp(22)
        self.add_widget(title_label)
        if subtitle:
            sub = Label(text=subtitle, font_size=theme.F_TINY, color=theme.hex_rgba(theme.TEXT_MUTED),
                        halign="center", valign="top", markup=False)
            sub.text_size = (dp(170), None)
            sub.size_hint_y = None
            sub.bind(texture_size=lambda w, *_: setattr(w, "height", w.texture_size[1]))
            self.add_widget(sub)
        self.add_widget(Widget(size_hint_y=1))
        if action_text and on_action:
            btn = PillButton(action_text, icon="map", bg=theme.SURFACE_2, fg=theme.AMBER,
                             font_size=theme.F_SMALL, callback=lambda *_: on_action(),
                             height=dp(40))
            self.add_widget(btn)


class DogTile(TapPanel):
    """首页马赛克里的狗狗瓷砖。"""

    height_factor = NumericProperty(1.0)

    def __init__(self, dog: NearbyDog, color_hex: str,
                 callback: Optional[Callable] = None, factor: float = 1.0, **kwargs):
        super().__init__(orientation="vertical", padding=(dp(6), dp(9)), spacing=dp(1),
                         bg=theme.hex_rgba(theme.SURFACE), radius=theme.RADIUS, **kwargs)
        self.dog = dog
        self.height_factor = factor
        self.callback = callback
        self._avatar = DogAvatar(color_hex=color_hex, seed=dog.seed, size_hint=(1, 1))
        self._name = make_label(dog.name, theme.F_H2, theme.TEXT, bold=True, halign="center")
        self._name.size_hint_y = None
        self._name.height = dp(24)
        self._meta = make_label(f"{fmt_distance(dog.distance_m)} · Lv.{dog.level}",
                                theme.F_TINY, theme.TEXT_MUTED, halign="center")
        self._meta.size_hint_y = None
        self._meta.height = dp(16)
        self.add_widget(self._avatar)
        self.add_widget(self._name)
        self.add_widget(self._meta)


class StatTile(Panel):
    """数据小卡：大数字 + 说明。"""

    def __init__(self, value: str = "--", caption: str = "", color: str = theme.TEXT,
                 icon: str = "", note: str = "", **kwargs):
        super().__init__(padding=(dp(13), dp(9)), spacing=dp(1), **kwargs)
        self._color = color
        top = BoxLayout(size_hint_y=None, height=dp(30), spacing=dp(4))
        self._value = make_label(value, theme.F_H1, color, bold=True)
        top.add_widget(self._value)
        top.add_widget(Widget())
        if icon:
            top.add_widget(IconWidget(name=icon, color=color, icon_size=dp(17),
                                      size_hint=(None, None), size=(dp(17), dp(17))))
        self.add_widget(top)
        self._caption = make_label(caption, theme.F_SMALL, theme.TEXT_MUTED)
        self._caption.size_hint_y = None
        self._caption.height = dp(17)
        self.add_widget(self._caption)
        self._note = None
        if note:
            self._note = make_label(note, theme.F_TINY, theme.TEXT_MUTED)
            self._note.size_hint_y = None
            self._note.height = dp(14)
            self.add_widget(self._note)

    def update(self, value: Optional[str] = None, caption: Optional[str] = None,
               note: Optional[str] = None, color: Optional[str] = None) -> None:
        if value is not None:
            self._value.text = value
        if caption is not None:
            self._caption.text = caption
        if note is not None and self._note is not None:
            self._note.text = note
        if color is not None:
            self._color = color
            self._value.color = theme.hex_rgba(color)


class ChallengeBanner(Panel):
    """首页"我被冒犯啦！"横幅，只在被挑战时出现。"""

    def __init__(self, dog: NearbyDog, color_hex: str,
                 on_accept: Callable, on_decline: Callable, **kwargs):
        super().__init__(orientation="vertical", padding=(dp(14), dp(10)), spacing=dp(6),
                         bg=theme.hex_rgba("#2A1016"), border=theme.hex_rgba(theme.RED, 0.45),
                         radius=theme.RADIUS, **kwargs)
        self.size_hint_y = None
        self.height = dp(118)

        top = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(10))
        top.add_widget(DogAvatar(color_hex=color_hex, seed=dog.seed,
                                 size_hint=(None, 1), width=dp(50)))
        texts = BoxLayout(orientation="vertical", spacing=dp(0))
        title = make_label("我被冒犯啦！", theme.F_SMALL, theme.RED, bold=True)
        title.size_hint_y = None
        title.height = dp(18)
        body = make_label(f"「{dog.name}」向你发起了决斗", theme.F_BODY, theme.TEXT, bold=True)
        body.size_hint_y = None
        body.height = dp(22)
        texts.add_widget(title)
        texts.add_widget(body)
        top.add_widget(texts)
        self.add_widget(top)

        bottom = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(8))
        hint = make_label(dog.mood or "它盯上你了", theme.F_TINY, theme.TEXT_MUTED)
        bottom.add_widget(hint)
        bottom.add_widget(Widget())
        decline = PillButton("忍了", fg=theme.TEXT_DIM, bg=theme.SURFACE_2,
                             callback=lambda *_: on_decline(), height=dp(34),
                             font_size=theme.F_TINY, bold=False, radius=dp(17))
        decline.size_hint_x = None
        decline.width = dp(58)
        accept = PillButton("应战", icon="sword", fg="#2A0A0A", bg=theme.RED,
                            callback=lambda *_: on_accept(), height=dp(34),
                            font_size=theme.F_TINY, radius=dp(17))
        accept.size_hint_x = None
        accept.width = dp(82)
        bottom.add_widget(decline)
        bottom.add_widget(accept)
        self.add_widget(bottom)


class DogRow(ButtonBehavior, Panel):
    """列表行：头像 + 名字 + 数据 + 右侧动作。"""

    def __init__(self, dog: NearbyDog, color_hex: str, right_text: str = "",
                 callback: Optional[Callable] = None, **kwargs):
        super().__init__(orientation="horizontal", padding=(dp(10), dp(8)), spacing=dp(10),
                         bg=theme.hex_rgba(theme.SURFACE_2), radius=theme.RADIUS_SM,
                         shadow=False, **kwargs)
        self.size_hint_y = None
        self.height = dp(64)
        self.callback = callback
        self.add_widget(DogAvatar(color_hex=color_hex, seed=dog.seed, ring=False,
                                  size_hint=(None, 1), width=dp(46)))
        texts = BoxLayout(orientation="vertical", spacing=dp(0))
        name = make_label(dog.name, theme.F_BODY, theme.TEXT, bold=True)
        name.size_hint_y = None
        name.height = dp(20)
        meta = make_label(f"Lv.{dog.level} · {dog.age_days} 天 · 尿意 {dog.urine}",
                          theme.F_TINY, theme.TEXT_MUTED)
        meta.size_hint_y = None
        meta.height = dp(16)
        texts.add_widget(name)
        texts.add_widget(meta)
        self.add_widget(texts)
        self.add_widget(Widget())
        if right_text:
            self.add_widget(Chip(right_text, fg=theme.hex_rgba(color_hex),
                                 bg=theme.hex_rgba(color_hex, 0.12)))

    def on_release(self):
        if self.callback:
            self.callback(self)
