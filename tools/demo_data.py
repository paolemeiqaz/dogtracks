"""开发工具：填充一份好看的演示存档（截图/演示用）。"""

from __future__ import annotations

import math
import random
import time
from typing import Tuple

from dogtracks.geometry import destination
from dogtracks.models import Territory
from dogtracks.service import GameService


def _loop(center: Tuple[float, float], radius: float, seed: int) -> list:
    rng = random.Random(seed)
    pts = []
    n = rng.choice((7, 8, 9))
    for i in range(n):
        bearing = i * 360.0 / n + rng.uniform(-6, 6)
        r = radius * (0.72 + rng.random() * 0.55)
        pts.append(destination(center, bearing, r))
    return pts


def seed(service: GameService, now: float | None = None) -> None:
    now = now or time.time()
    profile = service.profile
    profile.name = "小汪"
    profile.coins = 7
    profile.created_at = now - 12 * 86400
    profile.stats.update({"loops": 5, "pees": 3, "distance_m": 3260.0,
                          "duel_wins": 2, "duel_losses": 1, "coins_earned": 2, "runs": 6})
    profile.achievements = ["first_turf", "loop5", "win1", "run5k"]
    center = service.current_center()

    service.territories = []
    for i, (dx, dy, radius) in enumerate(((0, 0, 55), (140, 60, 42), (-120, 130, 48))):
        c = destination(center, (i * 120 + 20) % 360, 110 + i * 40)
        t = Territory.from_loop(profile, _loop(c, radius, 100 + i), now - (i + 1) * 3600)
        service.territories.append(t)
    service.territories.append(Territory.from_pee(profile, destination(center, 300, 60),
                                                  now - 900))
    service.ledger.settle(now, profile.created_at)
    try:
        service.ledger.consume(3, now)
    except Exception:
        pass
    service.refresh(now)
    # 演示"跑步加成"：假装打开 App 后已经跑了 860 米（+86% 胜率）
    service.session_distance_m = 860.0
    service.save()
