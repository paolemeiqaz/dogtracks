"""地图页：我的位置、我的领地、附近狗狗和它们的地盘。"""

from __future__ import annotations

from typing import Callable, Optional

from kivy.graphics import Color, Ellipse, Line, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget

from .. import theme
from ...service import GameService
from ..mapview import MapView, label_texture
from ..widgets import Chip, IconButton, Panel, PillButton, make_label
from ... import social
from ...geometry import fmt_area, fmt_distance
from ...models import NearbyDog


class ColorDot(Widget):
    def __init__(self, color: str = theme.BLUE, diameter: float = dp(12), **kwargs):
        super().__init__(**kwargs)
        self.size_hint = (None, None)
        self.size = (diameter, diameter)
        self._color = color
        self.bind(pos=self._redraw, size=self._redraw)
        self._redraw()

    def set_color(self, color: str):
        self._color = color
        self._redraw()

    def _redraw(self, *_args):
        self.canvas.clear()
        with self.canvas:
            Color(*theme.hex_rgba(self._color))
            Ellipse(pos=self.pos, size=self.size)


class ScaleBar(Widget):
    def __init__(self, mapview: MapView, **kwargs):
        super().__init__(**kwargs)
        self.mapview = mapview
        self.size_hint = (None, None)
        self.size = (dp(110), dp(22))
        self._last_mpp = 0.0
        from kivy.clock import Clock

        Clock.schedule_interval(self._tick, 0.35)

    def _tick(self, _dt):
        if abs(self.mapview.mpp - self._last_mpp) > 1e-4:
            self._last_mpp = self.mapview.mpp
            self._redraw()

    def on_touch_down(self, touch):
        return False

    def on_touch_move(self, touch):
        return False

    def on_touch_up(self, touch):
        return False

    def _redraw(self):
        self.canvas.clear()
        mpp = self.mapview.mpp
        target_m = dp(60) * mpp
        nice = 10 ** 3
        for candidate in (10, 20, 50, 100, 200, 500, 1000, 2000):
            if candidate <= target_m:
                nice = candidate
        width = nice / mpp
        with self.canvas:
            Color(*theme.hex_rgba("#FFFFFF", 0.55))
            Line(points=[self.x, self.y + dp(8), self.x + width, self.y + dp(8)],
                 width=dp(1.4))
            Line(points=[self.x, self.y + dp(5), self.x, self.y + dp(11)], width=dp(1.4))
            Line(points=[self.x + width, self.y + dp(5), self.x + width, self.y + dp(11)],
                 width=dp(1.4))
            tex = label_texture(f"{nice} m", dp(10), theme.hex_rgba("#FFFFFF", 0.75))
            if tex:
                from kivy.graphics import Rectangle

                Color(1, 1, 1, 1)
                self.canvas.add(Rectangle(texture=tex, pos=(self.x + 2, self.y - dp(2)),
                                          size=tex.size))


class MapScreen(FloatLayout):
    def __init__(self, service: GameService,
                 on_run: Callable[[], None], on_pee: Callable[[], None],
                 on_duel: Callable[[NearbyDog], None], **kwargs):
        super().__init__(**kwargs)
        self.service = service
        self._on_run = on_run
        self._on_pee = on_pee
        self._on_duel = on_duel
        self._fitted = False

        self.map = MapView(center=service.current_center(), mpp=0.85)
        self.map.pos_hint = {"x": 0, "y": 0}
        self.map.on_pick_dog = self._pick_dog
        self.add_widget(self.map)

        top = BoxLayout(orientation="horizontal", size_hint=(1, None), height=dp(30),
                        pos_hint={"x": 0, "top": 1},
                        padding=(theme.PAD, dp(8), theme.PAD, 0), spacing=dp(8))
        self.loc_chip = Chip("北斗定位", fg=theme.TEXT_DIM, bg=theme.hex_rgba("#0B1217", 0.85),
                             dot=theme.GREEN)
        self.area_chip = Chip("领地 0 块", fg=theme.TEXT_DIM, bg=theme.hex_rgba("#0B1217", 0.85),
                              dot=theme.AMBER)
        top.add_widget(self.loc_chip)
        top.add_widget(self.area_chip)
        top.add_widget(Widget())
        self.add_widget(top)

        ctrl = BoxLayout(orientation="vertical", size_hint=(None, None), width=dp(44),
                         height=dp(44 * 3 + 20), spacing=dp(10),
                         pos_hint={"right": 0.96, "center_y": 0.58})
        ctrl.add_widget(IconButton("plus", color=theme.TEXT, bg=theme.hex_rgba(theme.SURFACE, 0.92),
                                   callback=lambda *_: self._zoom(1.4), border=theme.BORDER_SOFT))
        ctrl.add_widget(IconButton("minus", color=theme.TEXT, bg=theme.hex_rgba(theme.SURFACE, 0.92),
                                   callback=lambda *_: self._zoom(1 / 1.4), border=theme.BORDER_SOFT))
        ctrl.add_widget(IconButton("target", color=theme.AMBER, bg=theme.hex_rgba(theme.SURFACE, 0.92),
                                   callback=lambda *_: self.recenter(), border=theme.BORDER_SOFT))
        self.add_widget(ctrl)

        self.scale = ScaleBar(self.map)
        self.scale.pos_hint = {"x": 0.06, "y": 0.30}
        self.add_widget(self.scale)

        sheet = Panel(orientation="vertical", size_hint=(1, None), height=dp(156),
                      pos_hint={"x": 0, "y": 0},
                      padding=(theme.PAD, dp(14), theme.PAD, dp(14)), spacing=dp(9),
                      radius=(theme.RADIUS_LG, theme.RADIUS_LG, 0, 0),
                      bg=theme.hex_rgba("#0E181E", 0.97))
        self.add_widget(sheet)

        row1 = BoxLayout(size_hint_y=None, height=dp(22), spacing=dp(7))
        self.color_dot = ColorDot(theme.AMBER)
        row1.add_widget(self.color_dot)
        self.color_label = make_label("我的颜色 · 随机", theme.F_SMALL, theme.TEXT_DIM)
        row1.add_widget(self.color_label)
        row1.add_widget(Widget())
        self.summary_label = make_label("", theme.F_TINY, theme.TEXT_MUTED)
        row1.add_widget(self.summary_label)
        sheet.add_widget(row1)

        buttons = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(9))
        self.run_btn = PillButton("开始跑步", icon="play", bg=theme.AMBER, fg="#1A1205",
                                  height=dp(52), font_size=theme.F_H2,
                                  callback=lambda *_: self._on_run())
        self.pee_btn = PillButton("撒尿 -1", icon="drop", bg=theme.hex_rgba(theme.AQUA, 0.14),
                                  fg=theme.AQUA, height=dp(52), font_size=theme.F_SMALL,
                                  callback=lambda *_: self._on_pee())
        self.pee_btn.size_hint_x = 0.42
        buttons.add_widget(self.run_btn)
        buttons.add_widget(self.pee_btn)
        sheet.add_widget(buttons)

        self.note = make_label("尿意值 10 · 周日 00:00 过期", theme.F_TINY, theme.TEXT_MUTED)
        self.note.size_hint_y = None
        self.note.height = dp(15)
        sheet.add_widget(self.note)

        self.bind(pos=self._on_resize, size=self._on_resize)

    # ------------------------------------------------------------ 交互
    def _on_resize(self, *_args):
        self.scale.pos = (self.x + dp(20), self.y + dp(210))
        self.scale._redraw()

    def _zoom(self, factor: float):
        self.map.zoom_by(factor)
        self._sync_scale()

    def _sync_scale(self):
        self.scale._redraw()

    def recenter(self):
        fix = self.service.fix
        center = (fix["lat"], fix["lon"]) if fix else self.service.current_center()
        self.map.pan_to(center[0], center[1], follow=True)

    def _pick_dog(self, data: dict):
        dog = next((d for d in self.service.dogs if d.id == data.get("id")), None)
        if dog:
            self._on_duel(dog)

    # ------------------------------------------------------------ 刷新
    def refresh(self) -> None:
        stats = self.service.stats()
        profile = self.service.profile
        color = theme.color_of(profile.color_id)
        self.color_dot.set_color(color)
        self.color_label.text = f"我的颜色 · {theme.color_name(profile.color_id)}"
        self.summary_label.text = f"领地 {stats['tiles']} 块 · {fmt_area(stats['area'])}"
        self.note.text = f"尿意值 {stats['urine']} · {stats['urine_expiry_text']}"
        self.loc_chip.set_text("北斗定位" if self.service.fix and
                               self.service.fix.get("source") == "gnss" else "模拟定位")
        self.area_chip.set_text(f"领地 {stats['tiles']} 块")

        dogs = self.service.nearby_dogs()
        territories = [
            {"points": t.points, "color": theme.color_of(t.color_id), "mine": True}
            for t in self.service.territories
        ]
        if self.service.is_online:
            # 联机模式下画真人玩家真实上传的领地
            for dog in dogs:
                for item in self.service.nearby_territories.get(dog.id, []):
                    territories.append({
                        "points": [tuple(p) for p in item.get("points", [])],
                        "color": theme.color_of(item.get("color_id", dog.color_id)),
                        "mine": False,
                    })
        else:
            for dog in dogs:
                territories.append({
                    "points": social.dog_territory(dog),
                    "color": theme.color_of(dog.color_id),
                    "mine": False,
                })
        self.map.set_scene(
            territories,
            [{"id": d.id, "name": d.name, "lat": d.lat, "lon": d.lon,
              "color": theme.color_of(d.color_id), "seed": d.seed} for d in dogs],
            color,
        )
        self.map.set_fix(self.service.fix)
        if not self._fitted and self.service.fix:
            points = [(self.service.fix["lat"], self.service.fix["lon"])]
            for t in self.service.territories:
                points.extend(t.points)
            points.extend([d.pos for d in dogs])
            self.map.fit_bounds(points, padding=0.22)
            self._fitted = True
        self._sync_scale()

    def on_map_panned(self):
        self._sync_scale()
