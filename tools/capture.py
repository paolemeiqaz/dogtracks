"""开发工具：稳定截图。

Kivy 的 glReadPixels 读到的是上一帧的缓冲，而 Kivy 是"有变化才重绘"，
所以直接截图经常拿到几秒前的画面。这里先强制重绘两帧，再在第三次 on_draw
时截图，确保拿到当前界面。
"""

from __future__ import annotations

import os

from kivy.clock import Clock
from kivy.core.window import Window


def capture(name: str, directory: str) -> str:
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, name + ".png")
    state = {"frames": 0, "done": False}

    def _snap(*_args):
        if state["done"]:
            return
        state["done"] = True
        Window.unbind(on_draw=_on_draw)
        result = Window.screenshot(name=path)
        print("SHOT", result)

    def _on_draw(*_args):
        state["frames"] += 1
        if state["frames"] < 3:
            Window.canvas.ask_update()
            return
        _snap()

    Window.bind(on_draw=_on_draw)
    Window.canvas.ask_update()
    # 兜底：万一窗口正好不重绘，也在 0.35s 后截一张
    Clock.schedule_once(_snap, 0.35)
    return path
