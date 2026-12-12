"""开发工具：依次切换页面并截图，用于检查视觉效果。

    python tools/shots.py
"""

import os
import sys
import tempfile

os.environ.setdefault("KIVY_NO_ARGS", "1")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_SHOT_DIR = os.path.join(ROOT, "shots")
_TMP = tempfile.mkdtemp(prefix="dogtracks-shots-")
os.environ["DOGTRACKS_DATA"] = _TMP

from kivy.config import Config

Config.set("graphics", "width", "412")
Config.set("graphics", "height", "892")
Config.set("graphics", "resizable", "0")
Config.set("graphics", "multisamples", "0")

from kivy.clock import Clock

from dogtracks.geometry import destination
from dogtracks.service import GameService
from dogtracks.ui.mainapp import DogTracksApp
from tools import demo_data
from tools.capture import capture


def shot(name: str) -> str:
    return capture(name, _SHOT_DIR)


class ShotApp(DogTracksApp):
    def build(self):
        self.service = GameService()
        demo_data.seed(self.service)
        self.service_override = self.service
        root = super().build()
        root._maybe_challenge = lambda: None
        self.steps = [
            (2.2, self.show_home),
            (0.6, lambda: shot("01_home")),
            (0.6, self.force_challenge),
            (3.2, lambda: shot("02_home_challenge")),
            (0.8, self.show_map),
            (1.0, lambda: shot("03_map")),
            (0.8, self.show_mine),
            (0.9, lambda: shot("04_mine")),
            (0.6, self.scroll_mine_bottom),
            (0.6, lambda: shot("05_mine_bottom")),
            (0.8, self.start_duel),
            (1.3, lambda: shot("06_duel")),
            (3.4, lambda: shot("07_duel_result")),
            (0.5, self.close_duel),
            (0.6, self.open_run),
            (1.2, lambda: shot("08_run")),
            (0.6, self.finish_run),
            (1.3, lambda: shot("09_run_success")),
            (0.6, self.close_run),
            (0.5, self.decline_challenge),
            (3.2, self.show_home),
            (0.8, lambda: shot("10_home_final")),
            (0.6, self.open_target_sheet),
            (0.9, lambda: shot("11_target_sheet")),
            (0.4, self.close_overlay),
            (0.5, self.open_rename),
            (0.8, lambda: shot("12_rename")),
            (0.4, self.close_overlay),
        ]
        return root

    def on_start(self):
        super().on_start()
        Clock.schedule_once(self._next, 1.0)

    def _next(self, _dt=None):
        if not self.steps:
            Clock.schedule_once(lambda _dt: self.stop(), 1.4)
            return
        delay, fn = self.steps.pop(0)
        Clock.schedule_once(lambda _dt: self._step(fn), delay)

    def _step(self, fn):
        try:
            fn()
        except Exception:
            import traceback

            traceback.print_exc()
        self._next()

    # ------------------------------------------------------------ 步骤
    def show_home(self):
        self.root_widget.show("home")

    def force_challenge(self):
        self.service.maybe_challenge(force=True)
        self.root_widget.screens["home"].refresh()
        self.root_widget.flush_notices()

    def show_map(self):
        self.root_widget.show("map")

    def show_mine(self):
        self.root_widget.show("mine")

    def scroll_mine_bottom(self):
        mine = self.root_widget.screens["mine"]
        mine.children[0].scroll_y = 0

    def start_duel(self):
        dogs = self.service.nearby_dogs()
        self.root_widget._start_duel(dogs[0])

    def close_duel(self):
        for child in list(self.root_widget.overlay.children):
            if hasattr(child, "_action") and hasattr(child, "plan"):
                child._action()

    def open_run(self):
        self.root_widget._open_run()

    def finish_run(self):
        run = self.root_widget.run_screen
        if run is None:
            return
        center = self.service.current_center()
        route = [destination(center, i * 40.0, 46.0) for i in range(9)]
        route.append(destination(center, 0.0, 2.0))
        for p in route:
            run.on_fix({"lat": p[0], "lon": p[1], "accuracy": 2.5, "source": "sim"})

    def close_run(self):
        self.root_widget._close_run()

    def decline_challenge(self):
        self.service.respond_incoming(False)
        self.root_widget.screens["home"].refresh()
        self.root_widget.flush_notices()

    def open_target_sheet(self):
        self.root_widget._pick_target()

    def open_rename(self):
        self.root_widget._rename_dialog()

    def close_overlay(self):
        for child in list(self.root_widget.overlay.children):
            if hasattr(child, "close"):
                child.close()


ShotApp().run()
