"""Kivy-iOS 入口。

kivy-ios 生成 Xcode 工程时要求项目根目录有一个 `main.py`：
    toolchain create DogTracks /path/to/D:\\xgsn
它会把 main.py、dogtracks/、assets/ 一起打进 App。

桌面端仍然用 `python run.py`，两者最终都调用同一个 `run.main()`。
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from run import main

if __name__ == "__main__":
    main()
