"""跑步圈地页：实时轨迹、距离、闭合判定与成功反馈。"""

from __future__ import annotations

from typing import Callable, Optional

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.widget import Widget

from .. import theme
from ..mapview import MapView
from ..overlays import Dialog, Overlay
from ..widgets import (
    Chip,
    DogAvatar,
    IconButton,
    IconWidget,
    Panel,
    PillButton,
    make_label,
    make_para,
)
from ... import config
from ...geometry import fmt_area, fmt_distance, fmt_duration, simplify_path
from ...service import GameError, GameService
from ...tracking import RunResult, RunSession


class Scrim(Widget):
    """半透明遮罩，用于成功卡片后面的压暗。"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.size_hint = (1, 1)
        self.bind(pos=self._redraw, size=self._redraw)
        self._redraw()

    def _redraw(self, *_args):
        self.canvas.clear()
        with self.canvas:
            Color(0, 0, 0, 0.55)
            Rectangle(pos=self.pos, size=self.size)


class StatColumn(BoxLayout):
    def __init__(self, value: str, caption: str, color: str = theme.TEXT, **kwargs):
        super().__init__(orientation="vertical", spacing=0, **kwargs)
        self._value = make_label(value, theme.F_H1, color, bold=True, halign="left")
        self._value.size_hint_y = None
        self._value.height = dp(28)
        self._caption = make_label(caption, theme.F_TINY, theme.TEXT_MUTED, halign="left")
        self._caption.size_hint_y = None
        self._caption.height = dp(15)
        self.add_widget(self._value)
        self.add_widget(self._caption)

    def set(self, value: str, caption: Optional[str] = None):
        self._value.text = value
        if caption is not None:
            self._caption.text = caption


class RunScreen(Overlay):
    def __init__(self, service: GameService, on_close: Callable[[], None],
                 on_saved: Callable[[], None], **kwargs):
        super().__init__(dim=0.0, dismissible=False, **kwargs)
        self.service = service
        self.session = RunSession()
        self._on_close = on_close
        self._on_saved = on_saved
        self._result: Optional[RunResult] = None
        self._finished = False
        self._build()
        self.map.set_fix(service.fix)
        self.map.show_trail = True
        self.start_run()

    # ------------------------------------------------------------ 构建
    def _build(self):
        self.map = MapView(center=self.service.current_center(), mpp=1.0)
        self.map.size_hint = (1, 1)
        self.add_widget(self.map)
        try:
            self.map.set_scene(
                [{"points": t.points, "color": theme.color_of(t.color_id), "mine": True}
                 for t in self.service.territories],
                [{"id": d.id, "name": d.name, "lat": d.lat, "lon": d.lon,
                  "color": theme.color_of(d.color_id), "seed": d.seed}
                 for d in self.service.nearby_dogs()],
                theme.color_of(self.service.profile.color_id),
            )
        except Exception:
            pass

        top = Panel(orientation="horizontal", size_hint=(1, None), height=dp(66),
                    pos_hint={"x": 0, "top": 1},
                    padding=(theme.PAD, dp(8), theme.PAD, dp(6)), spacing=dp(10),
                    radius=[0, 0, theme.RADIUS_LG, theme.RADIUS_LG], shadow=False,
                    bg=theme.hex_rgba("#0A1216", 0.9))
        self.add_widget(top)
        close = IconButton("x", color=theme.TEXT, bg=theme.hex_rgba(theme.SURFACE_2, 0.95),
                           size=dp(40), callback=lambda *_: self._confirm_close())
        top.add_widget(close)
        titles = BoxLayout(orientation="vertical", spacing=0)
        titles.add_widget(make_label("圈地", theme.F_H2, theme.TEXT, bold=True))
        self.route_hint = make_label("回到起点即可闭合", theme.F_TINY, theme.TEXT_MUTED)
        titles.add_widget(self.route_hint)
        top.add_widget(titles)
        top.add_widget(Widget())
        self.source_chip = Chip("模拟定位", fg=theme.TEXT_DIM,
                                bg=theme.hex_rgba(theme.SURFACE_2, 0.95), dot=theme.AQUA)
        top.add_widget(self.source_chip)

        bottom = Panel(orientation="vertical", size_hint=(1, None), height=dp(196),
                       pos_hint={"x": 0, "y": 0},
                       padding=(theme.PAD, dp(14), theme.PAD, dp(14)), spacing=dp(9),
                       bg=theme.hex_rgba("#0E181E", 0.98),
                       radius=(theme.RADIUS_LG, theme.RADIUS_LG, 0, 0))
        self.add_widget(bottom)
        stats = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        self.dist_stat = StatColumn("0 m", "距离")
        self.time_stat = StatColumn("00:00", "用时")
        self.pace_stat = StatColumn("--'--\"", "配速")
        self.gap_stat = StatColumn("--", "距起点", theme.AMBER)
        for s in (self.dist_stat, self.time_stat, self.pace_stat, self.gap_stat):
            stats.add_widget(s)
        bottom.add_widget(stats)

        self.hint = make_label("开始奔跑，绕一圈回到这里", theme.F_SMALL, theme.TEXT_DIM)
        self.hint.size_hint_y = None
        self.hint.height = dp(20)
        bottom.add_widget(self.hint)

        buttons = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(9))
        self.pause_btn = PillButton("暂停", icon="pause", bg=theme.SURFACE_2, fg=theme.TEXT,
                                    height=dp(52), callback=lambda *_: self._toggle_pause())
        self.finish_btn = PillButton("结束并保存", icon="flag", bg=theme.AMBER, fg="#1A1205",
                                     height=dp(52), font_size=theme.F_H2,
                                     callback=lambda *_: self._finish())
        self.pause_btn.size_hint_x = 0.42
        buttons.add_widget(self.pause_btn)
        buttons.add_widget(self.finish_btn)
        bottom.add_widget(buttons)

        self.success_scrim = Scrim()
        self.success_scrim.opacity = 0
        self.success_scrim.disabled = True
        self.add_widget(self.success_scrim)
        self.success = self._build_success()
        self.success.opacity = 0
        self.success.disabled = True
        self.add_widget(self.success)

    def _build_success(self) -> Panel:
        card = Panel(orientation="vertical", size_hint=(0.88, None),
                     pos_hint={"center_x": 0.5, "center_y": 0.56},
                     padding=(dp(22), dp(22)), spacing=dp(9),
                     bg=theme.hex_rgba(theme.SURFACE), radius=theme.RADIUS_LG)
        badge = IconWidget(name="check", color=theme.GREEN, icon_size=dp(46),
                           size_hint=(None, None), size=(dp(46), dp(46)))
        badge.pos_hint = {"center_x": 0.5}
        card.add_widget(badge)
        card.add_widget(make_label("闭合成功！", theme.F_TITLE, theme.TEXT, bold=True,
                                   halign="center"))
        self.success_area = make_label("", theme.F_H2, theme.GREEN, bold=True, halign="center")
        card.add_widget(self.success_area)
        self.success_error = make_label("", theme.F_SMALL, theme.TEXT_DIM, halign="center")
        card.add_widget(self.success_error)
        self.success_note = make_label("", theme.F_TINY, theme.TEXT_MUTED, halign="center")
        card.add_widget(self.success_note)
        card.add_widget(Widget(size_hint_y=None, height=dp(4)))
        again = PillButton("再跑一圈", bg=theme.SURFACE_2, fg=theme.TEXT,
                           callback=lambda *_: self._restart())
        done = PillButton("收下领地", icon="flag", bg=theme.AMBER, fg="#1A1205",
                          callback=lambda *_: self._close_now())
        card.add_widget(again)
        card.add_widget(done)
        card.height = dp(330)
        return card

    # ------------------------------------------------------------ 流程
    def on_fix(self, fix: dict):
        """由 App 把新的定位点喂进来。"""
        if self._finished:
            return
        self.map.set_fix(fix)
        if self.session.running:
            self.session.add_fix(fix["lat"], fix["lon"],
                                 accuracy=float(fix.get("accuracy") or 5.0))
            self.map.set_trail(self.session.points)

    def start_run(self):
        self.session.start()
        self._finished = False
        self._result = None
        self.map.set_trail([])
        if hasattr(self.service, "location") and hasattr(self.service.location, "begin_run"):
            self.service.location.begin_run()
        Clock.schedule_interval(self._tick, 0.4)

    def _tick(self, _dt):
        if self._finished:
            return
        now = self.session.duration()
        self.time_stat.set(fmt_duration(now))
        self.dist_stat.set(fmt_distance(self.session.distance_m))
        self.pace_stat.set(self.session.pace_text())
        err = self.session.close_error_m
        if self.session.points:
            self.gap_stat.set(f"{err:.0f} m")
        self.hint.text = self.session.hint()
        fix = self.service.fix
        if fix:
            self.source_chip.set_text("北斗定位" if fix.get("source") == "gnss" else "模拟定位")
        self.map.set_trail(self.session.points)
        self.map.set_fix(self.service.fix)
        if self.session.points and self.session.distance_m >= self.session.min_distance:
            result = self.session.evaluate()
            if result.ok:
                self._complete(result)

    def _complete(self, result: RunResult):
        if self._finished:
            return
        self._finished = True
        self._result = result
        Clock.unschedule(self._tick)
        if hasattr(self.service, "location") and hasattr(self.service.location, "end_run"):
            self.service.location.end_run()

        if self.service.is_online:
            self.hint.text = "正在把领地同步到服务器…"
            self.pause_btn.disabled = True
            self.finish_btn.disabled = True
            self.pause_btn.opacity = 0.45
            self.finish_btn.opacity = 0.45
            points = simplify_path(result.points, config.SIMPLIFY_TOLERANCE_M)
            self.service.push_loop_online(points, self._after_online_save)
            return

        try:
            territory = self.service.add_loop(result.points)
        except GameError as exc:
            self._finished = False
            self.hint.text = str(exc)
            Clock.schedule_interval(self._tick, 0.4)
            return
        self._show_success(territory.area_m2, result)
        self._on_saved()

    def _after_online_save(self, ok: bool, data):
        if ok and data:
            self._show_success(float(data.get("area_m2") or 0.0), self._result)
            self._on_saved()
            return
        self._finished = False
        self.pause_btn.disabled = False
        self.finish_btn.disabled = False
        self.pause_btn.opacity = 1.0
        self.finish_btn.opacity = 1.0
        self.hint.text = f"保存到服务器失败：{data}"
        Clock.schedule_interval(self._tick, 0.4)

    def _show_success(self, area_m2: float, result: RunResult):
        self.success_area.text = f"{fmt_area(area_m2)} 的领地"
        self.success_error.text = (f"闭合误差 {result.error_m:.1f} m · "
                                   f"用时 {fmt_duration(result.duration_s)}")
        self.success_note.text = (f"狗狗等级 Lv.{self.service.my_level} · "
                                  f"共 {self.service.my_tiles} 块地盘")
        self.success.disabled = False
        self.success.opacity = 0
        self.success_scrim.disabled = False
        self.success_scrim.opacity = 0
        self.pause_btn.disabled = True
        self.finish_btn.disabled = True
        self.pause_btn.opacity = 0.45
        self.finish_btn.opacity = 0.45
        Animation(opacity=1, d=0.25).start(self.success)
        Animation(opacity=1, d=0.25).start(self.success_scrim)
        self.hint.text = "这块地归你了"

    def _toggle_pause(self):
        if self._finished:
            return
        if self.session.paused:
            self.session.resume()
            self.pause_btn.text = "暂停"
            self.pause_btn.icon = "pause"
        else:
            self.session.pause()
            self.pause_btn.text = "继续"
            self.pause_btn.icon = "play"

    def _finish(self):
        if self._finished:
            return
        result = self.session.finish()
        if result.ok:
            self._complete(result)
            return
        self.session.resume()
        Clock.unschedule(self._tick)
        dlg = Dialog("还没闭合",
                     f"{result.reason}。距离起点还有 {result.error_m:.0f} m，"
                     f"跑回起点（误差 10m 内）就能圈地。",
                     [("继续跑", "primary", self._resume_after_stop),
                      ("放弃这一圈", "danger", self._close_now)])
        self.add_widget(dlg)
        dlg.open()

    def _resume_after_stop(self):
        self.session.finished_at = None
        Clock.schedule_interval(self._tick, 0.4)

    def _confirm_close(self):
        if self._finished or not self.session.points:
            self._close_now()
            return
        dlg = Dialog("结束这次奔跑？", "这一圈还没闭合，离开后不会圈到地。",
                     [("继续跑", "primary", None),
                      ("结束", "danger", self._close_now)])
        self.add_widget(dlg)
        dlg.open()

    def _restart(self):
        self.success.opacity = 0
        self.success.disabled = True
        self.success_scrim.opacity = 0
        self.success_scrim.disabled = True
        self.pause_btn.disabled = False
        self.finish_btn.disabled = False
        self.pause_btn.opacity = 1.0
        self.finish_btn.opacity = 1.0
        self.pause_btn.text = "暂停"
        self.pause_btn.icon = "pause"
        self._finished = False
        self.session.start()
        self.map.set_trail([])
        if hasattr(self.service, "location") and hasattr(self.service.location, "begin_run"):
            self.service.location.begin_run()
        Clock.schedule_interval(self._tick, 0.4)

    def _close_now(self):
        Clock.unschedule(self._tick)
        if hasattr(self.service, "location") and hasattr(self.service.location, "end_run"):
            self.service.location.end_run()
        self._on_close()
