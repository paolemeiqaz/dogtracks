"""决斗页：三回合比拼，实时胜率，胜者拿 1 枚硬币。"""

from __future__ import annotations

from typing import Callable, List, Optional

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.widget import Widget

from .. import theme
from ..overlays import Overlay
from ..widgets import Chip, DogAvatar, IconButton, IconWidget, Panel, PillButton, make_label
from ...duel import DuelPlan, rate_text, round_reading
from ...models import DuelRecord, DuelRound, NearbyDog, Profile


class VersusBar(Widget):
    left_rate = 50.0
    right_rate = 50.0

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.left_color = theme.AMBER
        self.right_color = theme.BLUE
        self._left = 50.0
        self.bind(pos=self._redraw, size=self._redraw)
        self._redraw()

    def set_rate(self, left: float, right: float, animate: bool = True):
        if animate:
            Animation(_left=left, d=0.5, t="out_cubic").start(self)
        else:
            self._left = left
        self.right_rate = right
        self._redraw()

    def _redraw(self, *_args):
        self.canvas.clear()
        h = self.size[1]
        r = h / 2.0
        x, y, w = self.pos[0], self.pos[1], self.size[0]
        with self.canvas:
            Color(*theme.hex_rgba(theme.SURFACE_3))
            RoundedRectangle(pos=self.pos, size=self.size, radius=[r])
            lw = max(h, w * max(0.02, min(0.98, self._left / 100.0)))
            Color(*theme.hex_rgba(self.left_color))
            RoundedRectangle(pos=(x, y), size=(lw, h), radius=[r])
            Color(*theme.hex_rgba(self.right_color))
            RoundedRectangle(pos=(x + lw, y), size=(max(h, w - lw), h), radius=[r])
            Color(1, 1, 1, 0.85)
            Ellipse(pos=(x + lw - dp(2), y + h / 2.0 - dp(2)), size=(dp(4), dp(4)))


class RoundRow(Panel):
    def __init__(self, round_: DuelRound, my_color: str, their_color: str, **kwargs):
        super().__init__(orientation="horizontal", size_hint_y=None, height=dp(56),
                         padding=(dp(12), dp(8)), spacing=dp(8),
                         bg=theme.hex_rgba(theme.SURFACE_2), radius=theme.RADIUS_SM,
                         shadow=False, **kwargs)
        self.round = round_
        self._my_color = my_color
        self._their_color = their_color
        label = BoxLayout(orientation="vertical", size_hint_x=0.34, spacing=0)
        label.add_widget(make_label(round_.label, theme.F_SMALL, theme.TEXT_DIM))
        label.add_widget(make_label(f"胜率 +{int(round(round_.weight * 100))}%",
                                    theme.F_TINY, theme.TEXT_MUTED))
        self.add_widget(label)
        self.my_value = make_label(f"{round_.mine:g}", theme.F_H2, theme.TEXT_MUTED,
                                   bold=True, halign="center")
        self.my_value.size_hint_x = None
        self.my_value.width = dp(64)
        self.their_value = make_label(f"{round_.theirs:g}", theme.F_H2, theme.TEXT_MUTED,
                                      bold=True, halign="center")
        self.their_value.size_hint_x = None
        self.their_value.width = dp(64)
        self.add_widget(self.my_value)
        vs = make_label("vs", theme.F_TINY, theme.TEXT_MUTED, halign="center")
        vs.size_hint_x = 0.2
        self.add_widget(vs)
        self.add_widget(self.their_value)
        self.bonus = make_label("", theme.F_TINY, theme.TEXT_MUTED, halign="right")
        self.bonus.size_hint_x = None
        self.bonus.width = dp(100)
        self.add_widget(self.bonus)
        self.revealed = False

    def reveal(self):
        self.revealed = True
        r = self.round
        self.my_value.color = theme.hex_rgba(theme.AMBER if r.winner == "me" else theme.TEXT_DIM)
        self.their_value.color = theme.hex_rgba(theme.BLUE if r.winner == "them" else theme.TEXT_DIM)
        if r.winner == "me":
            self.bonus.text = f"+{int(round(r.weight * 100))}% 你赢"
            self.bonus.color = theme.hex_rgba(theme.AMBER)
        elif r.winner == "them":
            self.bonus.text = f"+{int(round(r.weight * 100))}% 对方赢"
            self.bonus.color = theme.hex_rgba(theme.BLUE)
        else:
            self.bonus.text = "打平"
            self.bonus.color = theme.hex_rgba(theme.TEXT_MUTED)
        Animation(opacity=1.0, d=0.2).start(self)


class DuelScreen(Overlay):
    def __init__(self, service, dog: NearbyDog, plan: DuelPlan, record: DuelRecord,
                 on_close: Callable[[], None], **kwargs):
        super().__init__(dim=0.86, dismissible=False, **kwargs)
        self.service = service
        self.dog = dog
        self.plan = plan
        self.record = record
        self._on_close = on_close
        self._step = 0
        self._schedule = None
        self._finished = False
        self._build()
        self._run()

    # ------------------------------------------------------------ 构建
    def _build(self):
        my_color = theme.color_of(self.service.profile.color_id)
        their_color = theme.color_of(self.dog.color_id)
        card = Panel(orientation="vertical", size_hint=(0.94, None), height=dp(676),
                     pos_hint={"center_x": 0.5, "center_y": 0.5},
                     padding=(dp(16), dp(14)), spacing=dp(9),
                     bg=theme.hex_rgba(theme.SURFACE), radius=theme.RADIUS_LG)
        self.set_card(card)

        header = BoxLayout(size_hint_y=None, height=dp(30), spacing=dp(8))
        header.add_widget(make_label("决斗", theme.F_H2, theme.TEXT, bold=True))
        header.add_widget(Widget())
        self.round_chip = Chip("回合 1 / 3", fg=theme.TEXT_DIM,
                               bg=theme.hex_rgba(theme.SURFACE_2))
        header.add_widget(self.round_chip)
        close = IconButton("x", color=theme.TEXT_DIM, bg=theme.hex_rgba(theme.SURFACE_2),
                           size=dp(28), icon_size=dp(13),
                           callback=lambda *_: self._action())
        header.add_widget(close)
        card.add_widget(header)

        versus = BoxLayout(size_hint_y=None, height=dp(112), spacing=dp(6))
        versus.add_widget(self._fighter(self.service.profile.name, my_color,
                                        f"Lv.{self.plan.my_level} · 犬龄 {self.plan.my_age} 天",
                                        self._seed_me()))
        mid = BoxLayout(orientation="vertical", size_hint_x=0.26)
        mid.add_widget(Widget())
        vs = make_label("VS", theme.F_H2, theme.TEXT_MUTED, bold=True, halign="center")
        vs.size_hint_y = None
        vs.height = dp(22)
        mid.add_widget(vs)
        mid.add_widget(Widget())
        versus.add_widget(mid)
        versus.add_widget(self._fighter(self.dog.name, their_color,
                                        f"Lv.{self.plan.their_level} · 犬龄 {self.plan.their_age} 天",
                                        self.dog.seed))
        card.add_widget(versus)

        self.rate_row = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(6))
        self.my_rate_label = make_label(rate_text(50.0), theme.F_H2, theme.AMBER,
                                        bold=True, markup=True)
        self.my_rate_label.size_hint_x = 0.26
        self.their_rate_label = make_label("50.0%", theme.F_H2, theme.BLUE,
                                           bold=True, halign="right")
        self.their_rate_label.size_hint_x = 0.26
        self.rate_bar = VersusBar(size_hint_x=0.48)
        self.rate_bar.left_color = theme.AMBER
        self.rate_bar.right_color = theme.BLUE
        self.rate_bar._left = 50.0
        self.rate_row.add_widget(self.my_rate_label)
        self.rate_row.add_widget(self.rate_bar)
        self.rate_row.add_widget(self.their_rate_label)
        card.add_widget(self.rate_row)

        self.round_rows: List[RoundRow] = []
        for r in self.plan.rounds:
            row = RoundRow(r, my_color, their_color)
            row.opacity = 0.45
            self.round_rows.append(row)
            card.add_widget(row)

        # 规则 4：跑步加成
        self.bonus_row = Panel(orientation="horizontal", size_hint_y=None, height=dp(56),
                               padding=(dp(12), dp(8)), spacing=dp(8),
                               bg=theme.hex_rgba(theme.SURFACE_2), radius=theme.RADIUS_SM,
                               shadow=False, opacity=0.4)
        bonus_label = BoxLayout(orientation="vertical", spacing=0)
        bonus_label.add_widget(make_label("跑步加成", theme.F_SMALL, theme.TEXT_DIM))
        bonus_label.add_widget(make_label("每移动 1 米 +0.1%", theme.F_TINY, theme.TEXT_MUTED))
        self.bonus_row.add_widget(bonus_label)
        self.bonus_value = make_label(f"{self.plan.movement_m:.0f} m", theme.F_SMALL,
                                      theme.TEXT_MUTED, halign="right")
        self.bonus_value.size_hint_x = None
        self.bonus_value.width = dp(62)
        self.bonus_row.add_widget(self.bonus_value)
        self.bonus_pct = make_label(f"+{self.plan.bonus_rate:.1f}%", theme.F_H2,
                                    theme.AMBER, bold=True, halign="right")
        self.bonus_pct.size_hint_x = None
        self.bonus_pct.width = dp(88)
        self.bonus_row.add_widget(self.bonus_pct)
        card.add_widget(self.bonus_row)

        self.battle_log = make_label("决斗开始，三回合定胜负", theme.F_TINY, theme.TEXT_MUTED,
                                     halign="center")
        self.battle_log.size_hint_y = None
        self.battle_log.height = dp(18)
        card.add_widget(self.battle_log)

        card.add_widget(Widget())

        self.result_box = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(86),
                                    spacing=dp(3))
        self.result_title = make_label("", theme.F_TITLE, theme.TEXT, bold=True, halign="center")
        self.result_sub = make_label("", theme.F_SMALL, theme.TEXT_DIM, halign="center")
        self.result_box.add_widget(self.result_title)
        self.result_box.add_widget(self.result_sub)
        card.add_widget(self.result_box)

        self.action_btn = PillButton("跳过动画", bg=theme.SURFACE_2, fg=theme.TEXT_DIM,
                                     callback=lambda *_: self._action())
        card.add_widget(self.action_btn)

    def _seed_me(self) -> int:
        import hashlib

        return int(hashlib.md5(self.service.profile.id.encode()).hexdigest()[:8], 16) % 100000

    def _fighter(self, name: str, color: str, meta: str, seed: int) -> BoxLayout:
        box = BoxLayout(orientation="vertical", spacing=dp(2))
        avatar = DogAvatar(color_hex=color, seed=seed, size_hint=(1, 1))
        box.add_widget(avatar)
        box.add_widget(make_label(name, theme.F_H2, theme.TEXT, bold=True, halign="center"))
        meta_label = make_label(meta, theme.F_TINY, theme.TEXT_MUTED, halign="center")
        meta_label.size_hint_y = None
        meta_label.height = dp(15)
        box.add_widget(meta_label)
        return box

    # ------------------------------------------------------------ 动画
    def _run(self):
        times = [0.7, 1.7, 2.7]
        for i, t in enumerate(times):
            Clock.schedule_once(lambda _dt, idx=i: self._reveal(idx), t)
        Clock.schedule_once(lambda _dt: self._reveal_bonus(), 3.5)
        Clock.schedule_once(lambda _dt: self._show_result(), 4.4)

    def _reveal(self, index: int):
        if self._finished or index >= len(self.round_rows):
            return
        row = self.round_rows[index]
        if row.revealed:
            return
        row.reveal()
        self.round_chip.set_text(f"回合 {index + 1} / 3")
        self.battle_log.text = round_reading(row.round)
        self._update_rate(index)

    def _update_rate(self, index: int):
        # 从 50:50 平滑逼近"三回合基础胜率"，跑步加成单独在下一步揭示
        t = (index + 1) / float(len(self.round_rows) or 3)
        my_rate = 50.0 + (self.plan.my_base_rate - 50.0) * t
        self.rate_bar.set_rate(my_rate, 100.0 - my_rate)
        self.my_rate_label.text = f"[size=16]{my_rate:.1f}%[/size]"
        self.their_rate_label.text = f"{100.0 - my_rate:.1f}%"

    def _bar_rate(self) -> float:
        total = self.plan.my_rate + max(0.01, self.plan.their_rate)
        return max(0.5, min(99.5, self.plan.my_rate / total * 100.0))

    def _reveal_bonus(self):
        if self._finished:
            return
        self.bonus_row.opacity = 1.0
        self.bonus_value.color = theme.hex_rgba(theme.TEXT)
        self.round_chip.set_text("跑步加成")
        self.battle_log.text = (f"打开软件后移动了 {self.plan.movement_m:.0f} m，"
                                f"胜率 +{self.plan.bonus_rate:.1f}%")
        rate = self._bar_rate()
        self.rate_bar.set_rate(rate, 100.0 - rate)
        self.my_rate_label.text = rate_text(self.plan.my_rate)
        self.their_rate_label.text = f"{self.plan.their_rate:.1f}%"

    def _show_result(self):
        if self._finished:
            return
        self._finished = True
        for row in self.round_rows:
            row.reveal()
        self.bonus_row.opacity = 1.0
        rate = self._bar_rate()
        self.rate_bar.set_rate(rate, 100.0 - rate)
        self.my_rate_label.text = rate_text(self.plan.my_rate)
        self.their_rate_label.text = f"{self.plan.their_rate:.1f}%"
        if self.plan.winner == "me":
            self.result_title.text = "你赢了！"
            self.result_title.color = theme.hex_rgba(theme.AMBER)
            self.result_sub.text = (f"基础 {self.plan.my_base_rate:.1f}% + 跑步 "
                                    f"{self.plan.bonus_rate:.1f}% · +1 枚硬币")
            self.battle_log.text = "你的地盘更硬气，收下这枚硬币"
        else:
            self.result_title.text = "这局输了"
            self.result_title.color = theme.hex_rgba(theme.BLUE)
            self.result_sub.text = (self.plan.tiebreak or
                                    f"对方胜率 {self.plan.their_rate:.1f}%")
            self.battle_log.text = "回去多圈几块地，再来打过"
        self.round_chip.set_text("决斗结束")
        self.action_btn.text = "收下结果"
        self.action_btn.bg = theme.hex_rgba(theme.AMBER) if self.plan.winner == "me" \
            else theme.hex_rgba(theme.SURFACE_3)
        self.action_btn.fg = theme.hex_rgba("#1A1205") if self.plan.winner == "me" \
            else theme.hex_rgba(theme.TEXT)

    def _skip(self):
        if self._finished:
            return
        for row in self.round_rows:
            if not row.revealed:
                row.reveal()
        self._reveal_bonus()
        self._show_result()

    def _action(self):
        if self._finished:
            self.close()
            Clock.schedule_once(lambda _dt: self._on_close(), 0.16)
        else:
            self._skip()
