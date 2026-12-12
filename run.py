"""小狗撒尿 DogTracks 启动入口。

    python run.py

桌面端默认使用"模拟定位"（可在地图页体验跑步圈地）；
安卓端会走系统 GNSS（北斗包含在 GNSS 星座中）。
"""

from __future__ import annotations

import os
import sys

# 让 `python run.py` 直接可用，也方便打包工具识别入口
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

os.environ.setdefault("KIVY_NO_ARGS", "1")

from kivy.config import Config  # noqa: E402


def _configure_window() -> None:
    from dogtracks import config

    try:
        Config.set("graphics", "width", str(config.WINDOW_W))
        Config.set("graphics", "height", str(config.WINDOW_H))
        Config.set("graphics", "resizable", "1")
        Config.set("graphics", "multisamples", "0")
        Config.set("input", "mouse", "mouse,multitouch_on_demand")
        Config.set("kivy", "exit_on_escape", "1")
    except Exception:
        pass


def main() -> None:
    _configure_window()
    from dogtracks.ui.mainapp import DogTracksApp

    DogTracksApp().run()


if __name__ == "__main__":
    main()
