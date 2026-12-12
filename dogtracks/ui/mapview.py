"""地图画布：Web 墨卡托投影 + 矢量底图 + 领地/狗狗/我的位置。

没有网络底图时，用确定性哈希画一张"手绘城市地图"（街区、道路、公园、河），
这样离线也能看到有质感的地图，且同一个坐标永远长得一样。
"""

from __future__ import annotations

import math
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from kivy.clock import Clock
from kivy.core.text import Label as CoreLabel
from kivy.graphics import (
    Color,
    Ellipse,
    InstructionGroup,
    Line,
    Rectangle,
    RoundedRectangle,
    Triangle,
)
from kivy.metrics import dp
from kivy.uix.widget import Widget

from . import theme
from ..geometry import mercator_ll, mercator_xy, destination, polygon_centroid
from .avatar import draw_avatar

Point = Tuple[float, float]
_tile_cache: Dict[Tuple[str, int, float], object] = {}


def _hash2(ix: int, iy: int, salt: int = 0) -> int:
    h = (ix * 374761393 + iy * 668265263 + salt * 2147483647) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return h ^ (h >> 16)


def label_texture(text: str, size: float, color, bold: bool = False):
    """把文字渲染成可复用纹理（用于地图上的名字标注）。"""
    key = (text, int(size), tuple(color), bold)
    cached = _tile_cache.get(key)
    if cached is not None:
        return cached
    try:
        lbl = CoreLabel(text=text, font_size=size, color=color, bold=bold, markup=False)
        lbl.refresh()
        texture = lbl.texture
    except Exception:
        texture = None
    _tile_cache[key] = texture
    return texture


class MapView(Widget):
    """一块可拖动、可缩放的地图。"""

    def __init__(self, center: Point = (40.0169, 116.3906), mpp: float = 0.8, **kwargs):
        super().__init__(**kwargs)
        self.lat, self.lon = float(center[0]), float(center[1])
        self.mpp = float(mpp)                 # 米/像素
        self.follow = True
        self.show_trail = False
        self.trail: List[Point] = []
        self.my_fix: Optional[Dict] = None
        self.my_color = theme.AMBER
        self.territories: List[Dict] = []
        self.dogs: List[Dict] = []
        self.on_pick_dog: Optional[Callable[[Dict], None]] = None
        self.on_view_changed: Optional[Callable[["MapView"], None]] = None
        self._base = InstructionGroup()
        self._live = InstructionGroup()
        self.canvas.add(self._base)
        self.canvas.add(self._live)
        self._touches: Dict[int, List[float]] = {}
        self._pinch: Optional[float] = None
        self._pulse = 0.0
        self._last_size = (0, 0)
        self._last_center = (self.lat, self.lon)
        self._last_mpp = self.mpp
        self._dirty = True
        self.bind(pos=self._on_geometry, size=self._on_geometry)
        Clock.schedule_interval(self._tick, 1 / 30.0)

    # ------------------------------------------------------------ 外部接口
    def set_fix(self, fix: Optional[Dict]) -> None:
        self.my_fix = fix
        if fix:
            if self.follow:
                self.lat, self.lon = fix["lat"], fix["lon"]
            self._dirty = True

    def set_scene(self, territories: Sequence[Dict], dogs: Sequence[Dict],
                  my_color: str = theme.AMBER) -> None:
        self.territories = list(territories)
        self.dogs = list(dogs)
        self.my_color = my_color
        self._dirty = True

    def set_trail(self, trail: Sequence[Point]) -> None:
        self.trail = list(trail)
        self._dirty = True

    def pan_to(self, lat: float, lon: float, follow: bool = False) -> None:
        self.lat, self.lon = float(lat), float(lon)
        self.follow = follow
        self._dirty = True

    def zoom_by(self, factor: float) -> None:
        self.mpp = max(0.22, min(9.0, self.mpp / factor))
        self._dirty = True

    def fit_bounds(self, points: Sequence[Point], padding: float = 0.28) -> None:
        """让一组点全部落在视野内。"""
        if not points:
            return
        if self.width < 120 or self.height < 120:
            Clock.schedule_once(lambda _dt: self.fit_bounds(points, padding), 0.05)
            return
        xs, ys = [], []
        for lat, lon in points:
            x, y = mercator_xy((lat, lon))
            xs.append(x)
            ys.append(y)
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        self.lat, self.lon = mercator_ll((min_x + max_x) / 2.0, (min_y + max_y) / 2.0)
        w = max(30.0, max_x - min_x)
        h = max(30.0, max_y - min_y)
        avail_w = max(1.0, self.width * (1 - padding))
        avail_h = max(1.0, self.height * (1 - padding))
        self.mpp = max(0.22, min(9.0, max(w / avail_w, h / avail_h)))
        self.follow = False
        self._dirty = True

    # ------------------------------------------------------------ 坐标
    def to_screen(self, lat: float, lon: float) -> Tuple[float, float]:
        cx, cy = mercator_xy((self.lat, self.lon))
        x, y = mercator_xy((lat, lon))
        return (self.pos[0] + self.size[0] / 2.0 + (x - cx) / self.mpp,
                self.pos[1] + self.size[1] / 2.0 + (y - cy) / self.mpp)

    def to_latlon(self, sx: float, sy: float) -> Point:
        cx, cy = mercator_xy((self.lat, self.lon))
        x = cx + (sx - (self.pos[0] + self.size[0] / 2.0)) * self.mpp
        y = cy + (sy - (self.pos[1] + self.size[1] / 2.0)) * self.mpp
        return mercator_ll(x, y)

    def meters_per_pixel(self) -> float:
        return self.mpp

    # ------------------------------------------------------------ 刷新
    def _on_geometry(self, *_args):
        self._dirty = True

    def _tick(self, _dt: float):
        self._pulse = (self._pulse + _dt) % 2.4
        changed = (self._last_size != tuple(self.size) or self._last_center != (self.lat, self.lon)
                   or self._last_mpp != self.mpp or self._dirty)
        if changed:
            self._last_size = tuple(self.size)
            self._last_center = (self.lat, self.lon)
            self._last_mpp = self.mpp
            self._dirty = False
            self._redraw_base()
            self._redraw_live()
        elif self.my_fix or self.trail:
            self._redraw_live()

    # ------------------------------------------------------------ 底图
    def _redraw_base(self):
        g = self._base
        g.clear()
        if self.size[0] < 2 or self.size[1] < 2:
            return
        x0, y0 = self.pos
        w, h = self.size
        mpp = self.mpp
        cx, cy = mercator_xy((self.lat, self.lon))
        half_w = w / 2.0 * mpp
        half_h = h / 2.0 * mpp
        left, right = cx - half_w, cx + half_w
        bottom, top = cy - half_h, cy + half_h

        g.add(Color(*theme.hex_rgba("#0A1216")))
        g.add(Rectangle(pos=(x0, y0), size=(w, h)))

        cell = 72.0
        # 缩得很远时放大街区尺度，避免几千个矩形拖垮渲染
        while (((right - left) / cell) * ((top - bottom) / cell)) > 900 and cell < 2048:
            cell *= 2.0
        ix0, ix1 = int(math.floor(left / cell)), int(math.ceil(right / cell))
        iy0, iy1 = int(math.floor(bottom / cell)), int(math.ceil(top / cell))
        inset = cell * 0.12
        for ix in range(ix0, ix1 + 1):
            for iy in range(iy0, iy1 + 1):
                hsh = _hash2(ix, iy, 7)
                roll = hsh % 100
                bx = ix * cell
                by = iy * cell
                sx, sy = self.to_screen(*mercator_ll(bx + cell / 2.0, by + cell / 2.0))
                if not (x0 - cell / mpp <= sx <= x0 + w + cell / mpp and
                        y0 - cell / mpp <= sy <= y0 + h + cell / mpp):
                    continue
                bw = (cell - inset * 2) / mpp
                bh = (cell - inset * 2) / mpp
                if roll < 6:            # 水
                    color = "#0C2A35" if (hsh >> 8) % 2 == 0 else "#0D2E3A"
                elif roll < 17:         # 公园
                    color = "#12301F" if (hsh >> 8) % 2 == 0 else "#0F2A1C"
                elif roll < 21:         # 广场
                    color = "#1A262B"
                elif roll < 26:         # 空地
                    color = "#101B20"
                else:
                    shade = 0.9 + ((hsh >> 12) % 22) / 100.0
                    base = (0.082, 0.130, 0.152)
                    color = (base[0] * shade, base[1] * shade, base[2] * shade, 1.0)
                if isinstance(color, str):
                    g.add(Color(*theme.hex_rgba(color)))
                else:
                    g.add(Color(*color))
                g.add(RoundedRectangle(pos=(sx - bw / 2.0, sy - bh / 2.0),
                                        size=(bw, bh), radius=[max(1.5, cell / mpp * 0.05)]))
                g.add(Color(1, 1, 1, 0.035))
                g.add(Line(rounded_rectangle=(sx - bw / 2.0 + 1, sy - bh / 2.0 + 1,
                                             bw - 2, bh - 2, max(1.5, cell / mpp * 0.05)),
                           width=1.0))
                if roll < 6:
                    # 水面加一点波纹
                    g.add(Color(*theme.hex_rgba("#1B4B5A", 0.35)))
                    g.add(Line(points=[sx - bw * 0.32, sy, sx + bw * 0.32, sy],
                               width=max(1.0, dp(0.8))))
                elif roll < 17:
                    # 公园里点缀几棵树
                    for tx, ty in ((-0.22, -0.18), (0.16, 0.12), (0.24, -0.24)):
                        g.add(Color(*theme.hex_rgba("#1E4B31", 0.9)))
                        g.add(Ellipse(pos=(sx + bw * tx - bw * 0.05, sy + bh * ty - bh * 0.05),
                                      size=(bw * 0.1, bh * 0.1)))

        # 主干道：每 4 个街区的街道中心线
        road_color = "#20323B"
        g.add(Color(*theme.hex_rgba(road_color, 0.55)))
        for ix in range(ix0, ix1 + 2):
            if ix % 4:
                continue
            sx, _ = self.to_screen(*mercator_ll(ix * cell, self.lat))
            if x0 <= sx <= x0 + w:
                g.add(Line(points=[sx, y0, sx, y0 + h], width=max(1.0, 3.0 / mpp * 0.5)))
        for iy in range(iy0, iy1 + 2):
            if iy % 4:
                continue
            _, sy = self.to_screen(*mercator_ll(self.lat, iy * cell))
            if y0 <= sy <= y0 + h:
                g.add(Line(points=[x0, sy, x0 + w, sy], width=max(1.0, 3.0 / mpp * 0.5)))

        # 一条斜穿的主干道（让路网不那么规整）
        a1 = self.to_screen(*mercator_ll(cx - 2200, cy - 1800))
        a2 = self.to_screen(*mercator_ll(cx + 2200, cy + 1800))
        g.add(Color(0, 0, 0, 0.22))
        g.add(Line(points=[a1[0], a1[1], a2[0], a2[1]], width=max(4.0, 22.0 / mpp)))
        g.add(Color(*theme.hex_rgba("#0F1A20")))
        g.add(Line(points=[a1[0], a1[1], a2[0], a2[1]], width=max(2.0, 16.0 / mpp)))
        g.add(Color(*theme.hex_rgba("#3C5A66", 0.35)))
        g.add(Line(points=[a1[0], a1[1], a2[0], a2[1]], width=max(1.0, 1.2)))

        # 一条贯穿的河
        self._draw_river(g)

        # 领地
        for terr in self.territories:
            self._draw_territory(g, terr)

        # 狗狗
        for dog in self.dogs:
            self._draw_dog(g, dog)

        # 指北针底纹
        g.add(Color(*theme.hex_rgba("#FFFFFF", 0.04)))
        g.add(Line(circle=(x0 + w - dp(34), y0 + h - dp(38), dp(20)), width=1))

    def _draw_river(self, g: InstructionGroup):
        # 以当前视野为基准画一条正弦河，随地图平移缩放保持稳定
        cx, cy = mercator_xy((self.lat, self.lon))
        base_y = cy + 240.0
        pts = []
        for i in range(-40, 41):
            wx = cx + i * 60.0
            wy = base_y + math.sin(wx / 520.0) * 140.0 + math.sin(wx / 190.0) * 36.0
            pts.extend(self.to_screen(*mercator_ll(wx, wy)))
        if len(pts) >= 4:
            g.add(Color(*theme.hex_rgba("#0B2530")))
            g.add(Line(points=pts, width=max(2.0, 30.0 / self.mpp), cap="round", joint="round"))
            g.add(Color(*theme.hex_rgba("#164B5C", 0.45)))
            g.add(Line(points=pts, width=max(1.0, 10.0 / self.mpp), cap="round", joint="round"))

    def _draw_territory(self, g: InstructionGroup, terr: Dict):
        pts = terr.get("points") or []
        if len(pts) < 3:
            return
        screen = []
        for lat, lon in pts:
            screen.extend(self.to_screen(lat, lon))
        color = theme.hex_rgba(terr.get("color", theme.BLUE))
        mine = bool(terr.get("mine"))
        if mine:
            g.add(Color(color[0], color[1], color[2], 0.14))
            g.add(Line(points=screen, width=max(1.0, 11.0), close=True))
            g.add(Color(color[0], color[1], color[2], 0.95))
            g.add(Line(points=screen, width=max(2.0, 3.4), close=True))
        else:
            g.add(Color(color[0], color[1], color[2], 0.10))
            g.add(Line(points=screen, width=max(2.0, 1.8), close=True))
            g.add(Color(color[0], color[1], color[2], 0.60))
            g.add(Line(points=screen, width=max(1.0, 1.8), close=True))

    def _draw_dog(self, g: InstructionGroup, dog: Dict):
        lat, lon = dog.get("lat"), dog.get("lon")
        if lat is None or lon is None:
            return
        sx, sy = self.to_screen(lat, lon)
        if not (self.pos[0] - 40 <= sx <= self.right + 40 and
                self.pos[1] - 40 <= sy <= self.top + 40):
            return
        r = dp(15)
        color = theme.hex_rgba(dog.get("color", theme.BLUE))
        # 耳朵
        g.add(Color(color[0] * 0.68, color[1] * 0.68, color[2] * 0.68, 1))
        g.add(Triangle(points=[sx - r * 0.85, sy + r * 0.35,
                               sx - r * 0.35, sy + r * 0.95,
                               sx - r * 0.2, sy + r * 0.25]))
        g.add(Triangle(points=[sx + r * 0.85, sy + r * 0.35,
                               sx + r * 0.35, sy + r * 0.95,
                               sx + r * 0.2, sy + r * 0.25]))
        # 头
        g.add(Color(*color))
        g.add(Ellipse(pos=(sx - r, sy - r), size=(r * 2, r * 2)))
        g.add(Color(0.96, 0.87, 0.72, 1))
        g.add(Ellipse(pos=(sx - r * 0.66, sy - r * 0.68), size=(r * 1.32, r * 1.36)))
        # 眼睛与鼻子
        g.add(Color(0.16, 0.11, 0.09, 0.9))
        g.add(Ellipse(pos=(sx - r * 0.38, sy + r * 0.02), size=(r * 0.22, r * 0.24)))
        g.add(Ellipse(pos=(sx + r * 0.16, sy + r * 0.02), size=(r * 0.22, r * 0.24)))
        g.add(Ellipse(pos=(sx - r * 0.09, sy - r * 0.26), size=(r * 0.2, r * 0.16)))
        # 描边
        g.add(Color(*theme.hex_rgba("#0A1216", 0.85)))
        g.add(Line(circle=(sx, sy, r - 1), width=1.4))
        if self.mpp < 1.15:
            tex = label_texture(dog.get("name", ""), max(9.0, dp(9.5)),
                                theme.hex_rgba(theme.TEXT, 0.92), bold=True)
            if tex:
                tw, th = tex.size
                g.add(Color(0, 0, 0, 0.45))
                g.add(RoundedRectangle(pos=(sx - tw / 2 - dp(4), sy - r - th - dp(7)),
                                        size=(tw + dp(8), th + dp(3)), radius=[dp(5)]))
                g.add(Color(1, 1, 1, 1))
                g.add(Rectangle(texture=tex, pos=(sx - tw / 2, sy - r - th - dp(5.5)),
                                size=(tw, th)))

    # ------------------------------------------------------------ 动态层
    def _redraw_live(self):
        g = self._live
        g.clear()
        if self.size[0] < 2:
            return
        my = self.my_fix
        if self.show_trail and len(self.trail) > 1:
            pts = []
            for lat, lon in self.trail:
                pts.extend(self.to_screen(lat, lon))
            g.add(Color(*theme.hex_rgba(theme.AMBER, 0.28)))
            g.add(Line(points=pts, width=max(2.0, dp(9)), cap="round", joint="round"))
            g.add(Color(*theme.hex_rgba(theme.AMBER, 0.95)))
            g.add(Line(points=pts, width=max(1.5, dp(4)), cap="round", joint="round"))
            if self.trail:
                sx, sy = self.to_screen(*self.trail[0])
                g.add(Color(*theme.hex_rgba(theme.GREEN, 0.9)))
                g.add(Line(circle=(sx, sy, dp(6)), width=dp(2)))
        if my:
            sx, sy = self.to_screen(my["lat"], my["lon"])
            acc = max(6.0, (my.get("accuracy") or 8.0) / self.mpp)
            if acc < 400:
                g.add(Color(*theme.hex_rgba(self.my_color, 0.07)))
                g.add(Ellipse(pos=(sx - acc, sy - acc), size=(acc * 2, acc * 2)))
            t = self._pulse / 2.4
            ring = dp(10) + t * dp(26)
            g.add(Color(*theme.hex_rgba(self.my_color, 0.45 * (1 - t))))
            g.add(Line(circle=(sx, sy, ring), width=max(1.0, dp(2))))
            g.add(Color(*theme.hex_rgba(self.my_color, 0.25 * (1 - t))))
            g.add(Line(circle=(sx, sy, ring * 0.6), width=max(1.0, dp(1.5))))
            g.add(Color(*theme.hex_rgba("#0A1216", 0.9)))
            g.add(Ellipse(pos=(sx - dp(11), sy - dp(11)), size=(dp(22), dp(22))))
            g.add(Color(*theme.hex_rgba(self.my_color)))
            g.add(Ellipse(pos=(sx - dp(8), sy - dp(8)), size=(dp(16), dp(16))))
            g.add(Color(1, 1, 1, 0.95))
            g.add(Ellipse(pos=(sx - dp(3.2), sy - dp(3.2)), size=(dp(6.4), dp(6.4))))

    # ------------------------------------------------------------ 交互
    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return False
        if getattr(touch, "is_mouse_scrolling", False):
            factor = 1.18 if touch.button == "scrollup" else 1 / 1.18
            before = self.to_latlon(*touch.pos)
            self.zoom_by(factor)
            after = self.to_latlon(*touch.pos)
            bx, by = mercator_xy(before)
            ax, ay = mercator_xy(after)
            cx, cy = mercator_xy((self.lat, self.lon))
            self.lat, self.lon = mercator_ll(cx + (ax - bx), cy + (ay - by))
            self.follow = False
            self._dirty = True
            return True
        self._touches[touch.uid] = [touch.x, touch.y, touch.time_start, touch.x, touch.y]
        if len(self._touches) == 2:
            pts = list(self._touches.values())
            self._pinch = math.hypot(pts[0][0] - pts[1][0], pts[0][1] - pts[1][1])
        touch.grab(self)
        return True

    def on_touch_move(self, touch):
        if touch.uid not in self._touches:
            return False
        rec = self._touches[touch.uid]
        rec[3], rec[4] = touch.x, touch.y
        if len(self._touches) == 2:
            pts = list(self._touches.values())
            dist = math.hypot(pts[0][3] - pts[1][3], pts[0][4] - pts[1][4])
            if self._pinch and dist > 4:
                self.mpp = max(0.22, min(9.0, self.mpp * self._pinch / dist))
                self._pinch = dist
                self.follow = False
                self._dirty = True
            return True
        dx = touch.dx
        dy = touch.dy
        if abs(dx) + abs(dy) > 0.1:
            cx, cy = mercator_xy((self.lat, self.lon))
            self.lat, self.lon = mercator_ll(cx - dx * self.mpp, cy - dy * self.mpp)
            self.follow = False
            self._dirty = True
        return True

    def on_touch_up(self, touch):
        if touch.uid not in self._touches:
            return False
        rec = self._touches.pop(touch.uid, None)
        touch.ungrab(self)
        if len(self._touches) < 2:
            self._pinch = None
        if rec:
            moved = math.hypot(touch.x - rec[0], touch.y - rec[1])
            duration = touch.time_end - rec[2]
            if moved < dp(8) and duration < 0.35:
                self._handle_tap(touch.x, touch.y)
        return True

    def _handle_tap(self, sx: float, sy: float):
        best = None
        best_d = dp(30)
        for dog in self.dogs:
            dx, dy = self.to_screen(dog["lat"], dog["lon"])
            d = math.hypot(dx - sx, dy - sy)
            if d < best_d:
                best, best_d = dog, d
        if best and self.on_pick_dog:
            self.on_pick_dog(best)
