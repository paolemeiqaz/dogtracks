"""回归测试：没有 card 的 Overlay（跑步页/决斗页）必须把触摸交给按钮。

之前的 bug：Overlay.on_touch_down 在没有 card 时直接 return True，
导致"收下领地 / 再跑一圈"点不动。
"""

from __future__ import annotations

import os
import sys
import unittest

os.environ.setdefault("KIVY_NO_ARGS", "1")

if sys.platform.startswith("linux") and not (os.environ.get("DISPLAY") or
                                            os.environ.get("WAYLAND_DISPLAY")):
    raise unittest.SkipTest("没有图形环境，跳过 Kivy 触摸测试")

from kivy.metrics import dp  # noqa: E402

from dogtracks.ui.overlays import Overlay  # noqa: E402
from dogtracks.ui.widgets import PillButton  # noqa: E402


class FakeTouch:
    def __init__(self, pos):
        self.pos = pos
        self.x, self.y = pos
        self.uid = 1
        self.grab_current = None
        self.time_start = 0.0
        self.time_end = 0.0
        self.is_mouse_scrolling = False
        self.is_double_tap = False
        self.button = "left"
        self.profile = {"button": "left", "pos": "2d"}
        self.ud = {}

    def grab(self, widget):
        self.grab_current = widget

    def ungrab(self, widget):
        if self.grab_current is widget:
            self.grab_current = None


class OverlayTouchTest(unittest.TestCase):
    def test_button_gets_touched_without_card(self):
        overlay = Overlay(dim=0.0, dismissible=False)
        overlay.size = (400, 600)
        overlay.pos = (0, 0)
        clicked = {"value": False}
        button = PillButton("收下领地", bg="#FFC24B", fg="#000000",
                            callback=lambda *_: clicked.__setitem__("value", True),
                            size=(240, 60), size_hint=(None, None))
        button.pos = (80, 60)
        overlay.add_widget(button)

        touch = FakeTouch((200, 90))
        handled = overlay.on_touch_down(touch)
        overlay.on_touch_up(touch)
        self.assertTrue(handled)
        self.assertTrue(clicked["value"], "按钮没有收到点击，Overlay 又在吞触摸")

    def test_card_dismisses_on_scrim(self):
        overlay = Overlay(dim=0.5, dismissible=True)
        overlay.size = (400, 600)
        overlay.pos = (0, 0)
        card = PillButton("卡片", bg="#111111", fg="#FFFFFF",
                          size=(200, 100), size_hint=(None, None))
        card.pos = (100, 250)
        overlay.set_card(card)
        touch = FakeTouch((20, 20))
        handled = overlay.on_touch_down(touch)
        self.assertTrue(handled)


if __name__ == "__main__":
    unittest.main(verbosity=2)
