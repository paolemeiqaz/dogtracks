"""Kivy 应用本体。"""

from __future__ import annotations

from kivy.app import App
from kivy.core.window import Window

from .. import config
from ..service import GameService
from . import theme
from .app import Root
from .fonts import register_fonts


class DogTracksApp(App):
    title = f"{config.APP_NAME} {config.APP_NAME_EN}"

    def build(self):
        register_fonts()
        Window.clearcolor = theme.hex_rgba(theme.BG)
        try:
            Window.softinput_mode = "below_target"
        except Exception:
            pass
        self.service = getattr(self, "service_override", None) or GameService()
        self.root_widget = Root(self.service)
        return self.root_widget

    def on_start(self):
        self.root_widget.start()

    def on_stop(self):
        try:
            self.root_widget.stop()
        except Exception:
            pass

    def on_pause(self):
        self.service.save()
        return True

    def on_resume(self):
        self.root_widget._refresh_visible()
