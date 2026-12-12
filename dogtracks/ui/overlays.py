"""浮层：弹窗、底部选择面板、通用遮罩。"""

from __future__ import annotations

from typing import Callable, Optional, Sequence, Tuple

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

from . import theme
from .components import DogRow
from .widgets import Divider, Panel, PillButton, make_label, make_para
from ..models import NearbyDog


class Overlay(FloatLayout):
    """全屏遮罩 + 内容。默认点击遮罩关闭。"""

    def __init__(self, dim: float = 0.72, dismissible: bool = True, **kwargs):
        super().__init__(**kwargs)
        self.size_hint = (1, 1)
        self.dim = dim
        self.dismissible = dismissible
        self.card: Optional[Widget] = None
        self.opacity = 0.0
        self.bind(pos=self._redraw, size=self._redraw)
        self._redraw()

    def _redraw(self, *_args):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(0, 0, 0, self.dim)
            Rectangle(pos=self.pos, size=self.size)

    def set_card(self, card: Widget) -> Widget:
        self.card = card
        self.add_widget(card)
        return card

    def open(self) -> None:
        Animation(opacity=1.0, d=0.18).start(self)

    def close(self, *_args) -> None:
        anim = Animation(opacity=0.0, d=0.16)
        anim.bind(on_complete=lambda *_: self._remove())
        anim.start(self)

    def _remove(self):
        if self.parent:
            self.parent.remove_widget(self)

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return False
        if self.card is not None:
            if self.card.collide_point(*touch.pos):
                return super().on_touch_down(touch)
            if self.dismissible:
                self.close()
            return True
        # 没有 card 的浮层（跑步页、决斗页）把触摸交给子控件，
        # 否则"收下领地 / 再跑一圈"这类按钮会点不动。
        return super().on_touch_down(touch)


class Dialog(Overlay):
    """居中弹窗。"""

    def __init__(self, title: str, body: str = "",
                 actions: Sequence[Tuple[str, str, Callable]] = (),
                 extra: Sequence[Widget] = (),
                 dismissible: bool = True, width: float = 0.88, **kwargs):
        super().__init__(dim=0.66, dismissible=dismissible, **kwargs)
        card = Panel(
            orientation="vertical",
            size_hint=(width, None),
            padding=(dp(20), dp(18)),
            spacing=dp(12),
            bg=theme.hex_rgba(theme.SURFACE),
            radius=theme.RADIUS_LG,
        )
        title_label = make_label(title, theme.F_H2, theme.TEXT, bold=True)
        title_label.size_hint_y = None
        title_label.height = dp(24)
        card.add_widget(title_label)
        if body:
            card.add_widget(make_para(body, theme.F_SMALL, theme.TEXT_DIM))
        for widget in extra:
            card.add_widget(widget)
        if actions:
            card.add_widget(Divider())
            for label, kind, callback in actions:
                if kind == "primary":
                    btn = PillButton(label, bg=theme.AMBER, fg="#1A1205",
                                     callback=lambda *_a, cb=callback: self._act(cb))
                elif kind == "danger":
                    btn = PillButton(label, bg=theme.hex_rgba(theme.RED, 0.16), fg=theme.RED,
                                     callback=lambda *_a, cb=callback: self._act(cb))
                else:
                    btn = PillButton(label, bg=theme.SURFACE_2, fg=theme.TEXT_DIM,
                                     callback=lambda *_a, cb=callback: self._act(cb))
                btn.height = dp(48)
                card.add_widget(btn)
        self.set_card(card)
        card.pos_hint = {"center_x": 0.5, "center_y": 0.5}
        # 让高度随内容走，但不超过屏幕
        Clock.schedule_once(lambda _dt: self._fit(card), 0.02)

    def _fit(self, card: Panel):
        card.height = min(self.height * 0.88, max(dp(100), card.minimum_height))
        card.pos_hint = {"center_x": 0.5, "center_y": 0.5}

    def _act(self, callback: Callable):
        self.close()
        if callback:
            Clock.schedule_once(lambda _dt: callback(), 0.12)


class WaitingOverlay(Overlay):
    """发出决斗邀请后，等待真人对手应战。"""

    def __init__(self, opponent_name: str, on_cancel: Callable[[], None], **kwargs):
        super().__init__(dim=0.62, dismissible=False, **kwargs)
        card = Panel(
            orientation="vertical", size_hint=(0.86, None), height=dp(270),
            pos_hint={"center_x": 0.5, "center_y": 0.5},
            padding=(dp(22), dp(20)), spacing=dp(10),
            bg=theme.hex_rgba(theme.SURFACE), radius=theme.RADIUS_LG,
        )
        self.set_card(card)
        card.add_widget(make_label("决斗邀请已发出", theme.F_H2, theme.TEXT, bold=True,
                                   halign="center"))
        self.status = make_label(f"等待「{opponent_name}」应战", theme.F_BODY,
                                 theme.TEXT_DIM, halign="center")
        card.add_widget(self.status)
        dots = make_label("· · ·", theme.F_TITLE, theme.AMBER, bold=True, halign="center")
        card.add_widget(dots)
        anim = (Animation(opacity=0.25, d=0.55) + Animation(opacity=1.0, d=0.55))
        anim.repeat = True
        anim.start(dots)
        card.add_widget(make_label("对方打开 App 后，会在首页看到「我被冒犯啦！」",
                                   theme.F_TINY, theme.TEXT_MUTED, halign="center"))
        self.cancel_btn = PillButton("取消邀请", bg=theme.SURFACE_2, fg=theme.TEXT_DIM,
                                     callback=lambda *_: on_cancel())
        card.add_widget(self.cancel_btn)

    def set_status(self, text: str) -> None:
        self.status.text = text


class TargetSheet(Overlay):
    """从底部弹出的决斗对象选择面板。"""

    def __init__(self, dogs: Sequence[NearbyDog], color_of: Callable[[str], str],
                 on_pick: Callable[[NearbyDog], None], **kwargs):
        super().__init__(dim=0.6, dismissible=True, **kwargs)
        self._on_pick_cb = on_pick
        card = Panel(
            orientation="vertical",
            size_hint=(1, None),
            padding=(dp(18), dp(16)),
            spacing=dp(10),
            bg=theme.hex_rgba(theme.SURFACE),
            radius=(theme.RADIUS_LG, theme.RADIUS_LG, 0, 0),
        )
        self.set_card(card)
        header = BoxLayout(size_hint_y=None, height=dp(30), spacing=dp(8))
        header.add_widget(make_label("选择决斗对象", theme.F_H2, theme.TEXT, bold=True))
        header.add_widget(Widget())
        header.add_widget(make_label("三回合定胜负", theme.F_TINY, theme.TEXT_MUTED))
        card.add_widget(header)

        scroll = ScrollView(size_hint=(1, 1), do_scroll_x=False, bar_width=dp(3),
                            bar_color=theme.hex_rgba(theme.AMBER, 0.6))
        box = BoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))
        for dog in dogs:
            row = DogRow(dog, color_of(dog.color_id), right_text=f"{dog.level} 级",
                         callback=lambda r, d=dog: self._pick(d))
            box.add_widget(row)
        scroll.add_widget(box)
        card.add_widget(scroll)

        card.height = min(dp(520), dp(150) + len(dogs) * dp(70))
        card.pos_hint = {"x": 0, "y": 0}

    def open(self):
        super().open()
        if self.card:
            self.card.y = -self.card.height
            Animation(y=0, d=0.26, t="out_cubic").start(self.card)

    def _pick(self, dog: NearbyDog):
        self.close()
        Clock.schedule_once(lambda _dt: self._on_pick_cb(dog), 0.15)
