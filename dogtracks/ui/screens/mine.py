"""我的：尿意值、犬龄、等级、硬币、颜色、成就、设置。"""

from __future__ import annotations

import time
from typing import Callable, List, Optional

from kivy.graphics import Color, Ellipse, Line, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

from .. import theme
from ...service import ACHIEVEMENTS, GameService
from ..components import StatTile, ValuePill
from ..widgets import (
    Divider,
    DogAvatar,
    IconButton,
    IconWidget,
    Panel,
    PillButton,
    TapPanel,
    make_label,
    make_para,
)
from ... import config
from ...geometry import fmt_area, fmt_distance, polygon_centroid


def _fmt_date(ts: float) -> str:
    return time.strftime("%m.%d", time.localtime(ts))


class SectionTitle(BoxLayout):
    def __init__(self, title: str, hint: str = "", **kwargs):
        super().__init__(orientation="horizontal", size_hint_y=None, height=dp(26),
                         spacing=dp(8), **kwargs)
        self.add_widget(make_label(title, theme.F_H2, theme.TEXT, bold=True))
        self.add_widget(Widget())
        if hint:
            self.add_widget(make_label(hint, theme.F_TINY, theme.TEXT_MUTED))


class ColorDot(Widget):
    def __init__(self, color_hex: str = theme.BLUE, diameter: float = dp(30),
                 selected: bool = False, **kwargs):
        kwargs.setdefault("size_hint", (None, None))
        super().__init__(**kwargs)
        self.size = (diameter, diameter)
        self._color = color_hex
        self._selected = selected
        self.bind(pos=self._redraw, size=self._redraw)
        self._redraw()

    def set_state(self, color_hex: str, selected: bool):
        self._color = color_hex
        self._selected = selected
        self._redraw()

    def _redraw(self, *_args):
        self.canvas.clear()
        cx = self.pos[0] + self.size[0] / 2.0
        cy = self.pos[1] + self.size[1] / 2.0
        r = self.size[0] / 2.0
        with self.canvas:
            Color(*theme.hex_rgba(self._color, 0.16))
            Ellipse(pos=(cx - r, cy - r), size=(r * 2, r * 2))
            Color(*theme.hex_rgba(self._color))
            Ellipse(pos=(cx - r * 0.78, cy - r * 0.78), size=(r * 1.56, r * 1.56))
            if self._selected:
                Color(1, 1, 1, 0.95)
                Line(circle=(cx, cy, r - dp(1.5)), width=dp(1.6))


class Swatch(ButtonBehavior, BoxLayout):
    """颜色选择：圆形色块 + 名字。"""

    def __init__(self, color_id: str, name: str, kind: str, callback: Callable[[str], None],
                 **kwargs):
        super().__init__(orientation="vertical", spacing=dp(1), **kwargs)
        self.size_hint_y = None
        self.height = dp(78)
        self.color_id = color_id
        self.color_hex = theme.color_of(color_id)
        self.selected = False
        self.callback = callback
        dot_box = FloatLayout(size_hint_y=None, height=dp(42))
        self._dot = ColorDot(self.color_hex, diameter=dp(32))
        self._dot.pos_hint = {"center_x": 0.5, "center_y": 0.5}
        dot_box.add_widget(self._dot)
        self.add_widget(dot_box)
        self._name = make_label(name, theme.F_SMALL, theme.TEXT, bold=True, halign="center")
        self._name.size_hint_y = None
        self._name.height = dp(17)
        self.add_widget(self._name)
        self._kind = make_label(kind, theme.F_TINY, theme.TEXT_MUTED, halign="center")
        self._kind.size_hint_y = None
        self._kind.height = dp(14)
        self.add_widget(self._kind)

    def set_selected(self, selected: bool):
        self.selected = selected
        self._dot.set_state(self.color_hex, selected)

    def on_release(self):
        if self.callback:
            self.callback(self.color_id)


class Badge(Panel):
    def __init__(self, title: str, desc: str, unlocked: bool, **kwargs):
        super().__init__(orientation="vertical", padding=(dp(6), dp(7)), spacing=dp(2),
                         bg=theme.hex_rgba(theme.SURFACE if unlocked else "#0D1519"),
                         border=theme.hex_rgba(theme.PURPLE if unlocked else theme.BORDER_SOFT,
                                              0.5 if unlocked else 0.4),
                         radius=theme.RADIUS_SM, shadow=False, **kwargs)
        icon = IconWidget(name="sparkle" if unlocked else "paw",
                          color=theme.PURPLE if unlocked else theme.TEXT_MUTED,
                          icon_size=dp(17))
        icon.size_hint_y = None
        icon.height = dp(19)
        self.add_widget(icon)
        self.add_widget(make_label(title, theme.F_TINY,
                                   theme.TEXT if unlocked else theme.TEXT_MUTED, bold=True,
                                   halign="center"))
        sub = Label(text=desc if unlocked else "未解锁", font_size=theme.F_TINY - 0.5,
                    color=theme.hex_rgba(theme.TEXT_MUTED), halign="center", valign="middle",
                    shorten=True, max_lines=1)
        sub.size_hint_y = None
        sub.height = dp(14)
        self.add_widget(sub)


class SettingRow(ButtonBehavior, Panel):
    def __init__(self, icon: str, title: str, value: str,
                 callback: Optional[Callable] = None, danger: bool = False, **kwargs):
        super().__init__(orientation="horizontal", padding=(dp(14), dp(10)), spacing=dp(10),
                         bg=theme.hex_rgba(theme.SURFACE), radius=theme.RADIUS_SM,
                         shadow=False, **kwargs)
        self.size_hint_y = None
        self.height = dp(52)
        color = theme.RED if danger else theme.TEXT
        self.add_widget(IconWidget(name=icon, color=theme.RED if danger else theme.TEXT_DIM,
                                   icon_size=dp(18), size_hint=(None, None),
                                   size=(dp(18), dp(18))))
        self.add_widget(make_label(title, theme.F_BODY, color))
        self._value = make_label(value, theme.F_TINY, theme.TEXT_MUTED, halign="right")
        self._value.size_hint_x = None
        self._value.width = dp(150)
        self.add_widget(self._value)
        self.add_widget(IconWidget(name="chevron", color=theme.TEXT_MUTED, icon_size=dp(13),
                                   size_hint=(None, None), size=(dp(13), dp(13))))
        self.callback = callback

    def set_value(self, value: str):
        self._value.text = value

    def on_release(self):
        if self.callback:
            self.callback()


class MineScreen(FloatLayout):
    def __init__(self, service: GameService,
                 on_rename: Callable[[], None],
                 on_reset: Callable[[], None],
                 on_about: Callable[[], None],
                 on_help: Callable[[], None],
                 on_server: Callable[[], None], **kwargs):
        super().__init__(**kwargs)
        self.service = service
        self._on_rename = on_rename
        self._on_reset = on_reset
        self._on_about = on_about
        self._on_help = on_help
        self._on_server = on_server

        scroll = ScrollView(size_hint=(1, 1), do_scroll_x=False, bar_width=dp(3),
                            bar_color=theme.hex_rgba(theme.AMBER, 0.5))
        scroll.pos_hint = {"x": 0, "y": 0}
        self.add_widget(scroll)
        self.content = BoxLayout(orientation="vertical", size_hint_y=None,
                                 padding=(theme.PAD, dp(10), theme.PAD, dp(20)),
                                 spacing=dp(11))
        self.content.bind(minimum_height=self.content.setter("height"))
        scroll.add_widget(self.content)
        self._build()

    # ------------------------------------------------------------ 构建
    def _build(self):
        # 资料卡
        profile_card = Panel(orientation="horizontal", size_hint_y=None, height=dp(88),
                             padding=(dp(14), dp(12)), spacing=dp(12),
                             bg=theme.hex_rgba(theme.SURFACE), radius=theme.RADIUS_LG)
        self.avatar = DogAvatar(color_hex=theme.AMBER, seed=1, size_hint=(None, 1), width=dp(64))
        profile_card.add_widget(self.avatar)
        info = BoxLayout(orientation="vertical", spacing=dp(2))
        name_row = BoxLayout(size_hint_y=None, height=dp(26), spacing=dp(6))
        self.name_label = make_label("小汪", theme.F_H1, theme.TEXT, bold=True)
        name_row.add_widget(self.name_label)
        name_row.add_widget(Widget())
        name_row.add_widget(IconButton("edit", color=theme.TEXT_MUTED, bg=(0, 0, 0, 0),
                                       size=dp(24), icon_size=dp(13),
                                       callback=lambda *_: self._on_rename()))
        info.add_widget(name_row)
        self.meta_label = make_label("", theme.F_TINY, theme.TEXT_MUTED)
        self.meta_label.size_hint_y = None
        self.meta_label.height = dp(16)
        info.add_widget(self.meta_label)
        self.achievement_label = make_label("0 个成就", theme.F_TINY, theme.TEXT_MUTED)
        self.achievement_label.size_hint_y = None
        self.achievement_label.height = dp(16)
        info.add_widget(self.achievement_label)
        profile_card.add_widget(info)
        self.content.add_widget(profile_card)

        # 数据
        self.stats_grid = GridLayout(cols=2, spacing=dp(10), size_hint_y=None)
        self.stats_grid.bind(minimum_height=self.stats_grid.setter("height"))
        self.tile_urine = StatTile("0", "尿意值", theme.AQUA, icon="drop")
        self.tile_coins = StatTile("0", "硬币", theme.AMBER, icon="coin")
        self.tile_level = StatTile("Lv.1", "狗狗等级", theme.PURPLE, icon="sparkle")
        self.tile_tiles = StatTile("0", "领地", theme.GREEN, icon="flag")
        for tile in (self.tile_urine, self.tile_coins, self.tile_level, self.tile_tiles):
            tile.size_hint_y = None
            tile.height = dp(76)
            self.stats_grid.add_widget(tile)
        self.content.add_widget(self.stats_grid)

        # 颜色
        self.content.add_widget(SectionTitle("我的颜色", "三原色 + 三间色"))
        self.color_grid = GridLayout(cols=3, spacing=dp(4), size_hint_y=None, height=dp(162))
        self.swatches: List[Swatch] = []
        for color_id in theme.COLOR_ORDER:
            name, _, kind = theme.TERRITORY_COLORS[color_id]
            swatch = Swatch(color_id, name, kind, callback=self._set_color)
            self.swatches.append(swatch)
            self.color_grid.add_widget(swatch)
        self.content.add_widget(self.color_grid)

        # 领地
        self.content.add_widget(SectionTitle("我的地盘", "最近的圈地记录"))
        self.territory_box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(7))
        self.territory_box.bind(minimum_height=self.territory_box.setter("height"))
        self.content.add_widget(self.territory_box)

        # 成就
        self.content.add_widget(SectionTitle("成就", f"{len(ACHIEVEMENTS)} 枚徽章"))
        self.badge_grid = GridLayout(cols=4, spacing=dp(7), size_hint_y=None)
        self.badge_grid.bind(minimum_height=self.badge_grid.setter("height"))
        self.content.add_widget(self.badge_grid)

        # 设置
        self.content.add_widget(SectionTitle("设置"))
        self.setting_server = SettingRow("user", "联机服务器", "单机模式",
                                         callback=self._on_server)
        self.setting_loc = SettingRow("target", "定位来源", "北斗 / GNSS",
                                      callback=self._toggle_location)
        self.setting_map = SettingRow("map", "地图底图", "手绘示意",
                                      callback=self._toggle_map)
        self.setting_help = SettingRow("paw", "玩法说明", "怎么圈地、怎么决斗",
                                       callback=self._on_help)
        self.setting_about = SettingRow("sparkle", "关于小狗撒尿", config.VERSION,
                                        callback=self._on_about)
        self.setting_reset = SettingRow("refresh", "清空存档", "重新做一只小狗",
                                        callback=self._on_reset, danger=True)
        for row in (self.setting_server, self.setting_loc, self.setting_map,
                    self.setting_help, self.setting_about, self.setting_reset):
            self.content.add_widget(row)

        footer = make_label(f"小狗撒尿 DogTracks v{config.VERSION}-{config.BUILD_TAG} · 纯 Python + Kivy",
                            theme.F_TINY, theme.TEXT_MUTED, halign="center")
        footer.size_hint_y = None
        footer.height = dp(24)
        self.content.add_widget(footer)

    # ------------------------------------------------------------ 刷新
    def refresh(self) -> None:
        stats = self.service.stats()
        profile = self.service.profile
        self.avatar.color_hex = theme.color_of(profile.color_id)
        self.name_label.text = profile.name
        self.meta_label.text = (f"Lv.{stats['level']} · 犬龄 {stats['age_days']} 天 · "
                                f"注册于 {_fmt_date(profile.created_at)}")
        self.achievement_label.text = f"{len(profile.achievements)} 个成就 · {stats['coins']} 枚硬币"

        left, total = stats["urine_week_left"], stats["urine_week_total"]
        self.tile_urine.update(str(stats["urine"]), "尿意值", f"本周 {left}/{total}")
        self.tile_coins.update(str(stats["coins"]), "硬币", "决斗赢来的")
        self.tile_level.update(f"Lv.{stats['level']}", "狗狗等级",
                               f"再圈 {max(0, stats['level_need'] - stats['level_in'])} 块升级")
        self.tile_tiles.update(str(stats["tiles"]), "领地", fmt_area(stats["area"]))

        for swatch in self.swatches:
            swatch.set_selected(swatch.color_id == profile.color_id)

        # 领地列表
        self.territory_box.clear_widgets()
        recent = sorted(self.service.territories, key=lambda t: t.created_at, reverse=True)[:3]
        if not recent:
            empty = Panel(orientation="vertical", size_hint_y=None, height=dp(54),
                          padding=(dp(14), dp(10)), spacing=0,
                          bg=theme.hex_rgba(theme.SURFACE_2), shadow=False)
            empty.add_widget(make_label("还没有地盘，去跑一圈吧", theme.F_SMALL, theme.TEXT_MUTED))
            self.territory_box.add_widget(empty)
        for i, t in enumerate(recent):
            row = Panel(orientation="horizontal", size_hint_y=None, height=dp(48),
                        padding=(dp(12), dp(8)), spacing=dp(10),
                        bg=theme.hex_rgba(theme.SURFACE), radius=theme.RADIUS_SM,
                        shadow=False)
            color = theme.color_of(t.color_id)
            row.add_widget(IconWidget(name="flag" if t.kind == "loop" else "drop",
                                      color=color, icon_size=dp(15),
                                      size_hint=(None, None), size=(dp(15), dp(15))))
            row.add_widget(make_label("跑圈" if t.kind == "loop" else "尿点",
                                      theme.F_SMALL, theme.TEXT))
            row.add_widget(Widget())
            meta = make_label(f"{fmt_area(t.area_m2)} · {_fmt_date(t.created_at)}",
                              theme.F_TINY, theme.TEXT_MUTED, halign="right")
            meta.size_hint_x = None
            meta.width = dp(150)
            row.add_widget(meta)
            self.territory_box.add_widget(row)

        # 成就
        self.badge_grid.clear_widgets()
        for aid, title, desc in ACHIEVEMENTS:
            unlocked = aid in profile.achievements
            badge = Badge(title, desc if unlocked else "未解锁", unlocked)
            badge.size_hint_y = None
            badge.height = dp(72)
            self.badge_grid.add_widget(badge)

        loc = getattr(self.service, "location", None)
        loc_label = getattr(loc, "label", "北斗 / GNSS") if loc else "北斗 / GNSS"
        if loc is not None and getattr(loc, "running", False) is False and hasattr(loc, "_last_error") \
                and getattr(loc, "_last_error", ""):
            loc_label = "GNSS 不可用（模拟中）"
        self.setting_loc.set_value(loc_label)
        self.setting_map.set_value("手绘示意" if profile.map_mode != "tile" else "在线瓦片")
        if self.service.is_online:
            host = profile.server_url.replace("http://", "").replace("https://", "")
            self.setting_server.set_value(f"已连接 · {host}")
        elif profile.server_url:
            self.setting_server.set_value("未连接（点此重连）")
        else:
            self.setting_server.set_value("单机模式")

    # ------------------------------------------------------------ 交互
    def _set_color(self, color_id: str):
        self.service.set_color(color_id)
        self.service.emit("changed")
        self.refresh()

    def _toggle_location(self):
        mode = "sim" if self.service.profile.location_mode == "gnss" else "gnss"
        self.service.set_location_mode(mode)
        self.service.emit("changed")
        self.refresh()

    def _toggle_map(self):
        mode = "hand" if self.service.profile.map_mode != "hand" else "tile"
        self.service.set_map_mode(mode)
        self.service.emit("changed")
        self.refresh()
