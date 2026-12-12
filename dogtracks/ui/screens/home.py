"""首页：附近狗狗、发起决斗、被挑战横幅。"""

from __future__ import annotations

import hashlib
from typing import Callable, List, Optional

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.widget import Widget

from .. import theme
from ..components import ChallengeBanner, DogTile, EmptyTile, ValuePill
from ..widgets import DogAvatar, EvenGrid, MosaicLayout, PillButton, make_label
from ...models import NearbyDog
from ...service import GameService

#: 每块瓷砖的高度系数，制造错落感（不是规规矩矩一排）
TILE_FACTORS = (1.16, 0.92, 1.02, 1.10, 0.88, 1.06, 1.20, 0.96)


class HomeScreen(FloatLayout):
    def __init__(self, service: GameService,
                 on_duel: Callable[[NearbyDog], None],
                 on_accept: Callable[[], None],
                 on_decline: Callable[[], None],
                 on_pick: Callable[[], None],
                 on_map: Callable[[], None], **kwargs):
        super().__init__(**kwargs)
        self.service = service
        self._on_duel = on_duel
        self._on_accept = on_accept
        self._on_decline = on_decline
        self._on_pick = on_pick
        self._on_map = on_map
        self._seed = int(hashlib.md5(service.profile.id.encode()).hexdigest()[:8], 16) % 100000
        self._build()
        self.refresh()

    # ------------------------------------------------------------ 构建
    def _build(self):
        self.box = BoxLayout(orientation="vertical", size_hint=(1, 1),
                             padding=(theme.PAD, dp(8), theme.PAD, dp(4)),
                             spacing=dp(9))
        self.box.pos_hint = {"x": 0, "y": 0}
        self.add_widget(self.box)

        header = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(54),
                           spacing=dp(10))
        self.avatar = DogAvatar(color_hex=theme.AMBER, seed=self._seed,
                                size_hint=(None, 1), width=dp(54))
        header.add_widget(self.avatar)
        info = BoxLayout(orientation="vertical", spacing=0)
        self.name_label = make_label("小汪", theme.F_H2, theme.TEXT, bold=True)
        self.name_label.size_hint_y = None
        self.name_label.height = dp(24)
        self.meta_label = make_label("Lv.1 · 犬龄 0 天", theme.F_TINY, theme.TEXT_MUTED)
        self.meta_label.size_hint_y = None
        self.meta_label.height = dp(17)
        info.add_widget(self.name_label)
        info.add_widget(self.meta_label)
        header.add_widget(info)
        header.add_widget(Widget())
        pills = BoxLayout(orientation="vertical", size_hint=(None, 1), width=dp(72),
                          spacing=dp(4))
        self.coin_pill = ValuePill("coin", "0", theme.AMBER)
        self.urine_pill = ValuePill("drop", "0", theme.AQUA)
        pills.add_widget(self.coin_pill)
        pills.add_widget(self.urine_pill)
        header.add_widget(pills)
        self.box.add_widget(header)

        self.banner_holder = BoxLayout(size_hint_y=None, height=0, spacing=0)
        self.box.add_widget(self.banner_holder)

        title = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(26),
                          spacing=dp(8))
        title.add_widget(make_label("附近的狗狗", theme.F_H1, theme.TEXT, bold=True))
        title.add_widget(Widget())
        self.count_label = make_label("", theme.F_TINY, theme.TEXT_MUTED, halign="right")
        title.add_widget(self.count_label)
        self.box.add_widget(title)

        self.mosaic_box = FloatLayout(size_hint=(1, 1))
        self.box.add_widget(self.mosaic_box)
        self.mosaic = None

        action = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(66),
                           spacing=0)
        self.duel_btn = PillButton("发起决斗", icon="sword", bg=theme.AMBER, fg="#1A1205",
                                   font_size=theme.F_H2, height=dp(58),
                                   callback=lambda *_: self._on_pick())
        action.add_widget(self.duel_btn)
        self.box.add_widget(action)

    # ------------------------------------------------------------ 刷新
    def refresh(self) -> None:
        stats = self.service.stats()
        profile = self.service.profile
        self.avatar.color_hex = theme.color_of(profile.color_id)
        self.name_label.text = profile.name
        self.meta_label.text = f"Lv.{stats['level']} · 犬龄 {stats['age_days']} 天"
        self.coin_pill.set_text(str(stats["coins"]))
        self.urine_pill.set_text(str(stats["urine"]))

        dogs = self.service.nearby_dogs()
        if dogs:
            prefix = f"{len(dogs)} 只真人" if self.service.is_online else f"{len(dogs)} 只"
            self.count_label.text = f"{prefix} · 点击头像挑战"
        else:
            self.count_label.text = "附近还没有别的狗"

        self.mosaic_box.clear_widgets()
        self._build_mosaic(dogs)
        self._refresh_banner()
        self.box.do_layout()

    def _build_mosaic(self, dogs: List[NearbyDog]) -> None:
        if not dogs:
            empty = EmptyTile(
                "附近还没有别的狗",
                "把服务器地址告诉朋友，或者去地图跑一圈，让更多人看到你",
                icon="paw", action_text="去地图", on_action=self._on_map,
            )
            empty.pos_hint = {"x": 0, "y": 0}
            empty.size_hint = (1, 1)
            self.mosaic_box.add_widget(empty)
            self.mosaic = None
            return

        if len(dogs) <= 6:
            # 人少时用等大网格，避免出现"一根面条"式的高卡片
            grid = EvenGrid(size_hint=(1, 1), gap=dp(10), columns=2)
            grid.pos_hint = {"x": 0, "y": 0}
            self.mosaic_box.add_widget(grid)
            for dog in dogs:
                grid.add_widget(DogTile(
                    dog, theme.color_of(dog.color_id),
                    callback=lambda w, d=dog: self._on_duel(d),
                ))
            if len(dogs) % 2:
                grid.add_widget(EmptyTile(
                    f"附近只有 {len(dogs)} 只狗",
                    "再等等，或去地图圈一块地，让别人发现你",
                    icon="paw", action_text="去地图", on_action=self._on_map,
                ))
            self.mosaic = grid
            return

        mosaic = MosaicLayout(size_hint=(1, 1), gap=dp(10), columns=3)
        mosaic.pos_hint = {"x": 0, "y": 0}
        self.mosaic_box.add_widget(mosaic)
        for i, dog in enumerate(dogs):
            mosaic.add_widget(DogTile(
                dog, theme.color_of(dog.color_id),
                callback=lambda w, d=dog: self._on_duel(d),
                factor=TILE_FACTORS[i % len(TILE_FACTORS)],
            ))
        self.mosaic = mosaic

    def _refresh_banner(self) -> None:
        self.banner_holder.clear_widgets()
        incoming = self.service.incoming
        if incoming:
            banner = ChallengeBanner(
                incoming.dog, theme.color_of(incoming.dog.color_id),
                on_accept=self._on_accept, on_decline=self._on_decline,
            )
            self.banner_holder.add_widget(banner)
            self.banner_holder.height = banner.height
        else:
            self.banner_holder.height = 0
        # 横幅出现/消失会改变网格高度，立刻重排一次，避免旧位置盖住横幅
        self.box.do_layout()
        if self.mosaic is not None:
            self.mosaic._trigger_layout()
