"""小狗撒尿 · 联机服务器（纯标准库：HTTP + SQLite）。

启动：
    python server/app.py --host 0.0.0.0 --port 8765

设计目标：
* 无第三方依赖，Windows / Linux 直接跑；
* 服务端权威：领地面积、尿意值、等级、决斗结果、硬币都由服务器计算；
* SQLite 单文件，适合小规模真人联机；
* 与客户端共享 dogtracks 里的规则常量，避免两边数值不一致。
"""

from __future__ import annotations
