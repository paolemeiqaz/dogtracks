"""附近的狗狗：没有服务器时，用确定性的本地模拟生成一个热闹的狗公园。

同一个位置、同一天生成的结果稳定（换天 / 换地点才刷新），
头像、名字、配色、数据都不会在界面刷新时乱跳。
"""

from __future__ import annotations

import hashlib
import math
import random
import time
from datetime import datetime
from typing import Iterable, List, Sequence

from . import config
from .geometry import destination, haversine_m
from .models import COLOR_IDS, IncomingChallenge, NearbyDog, new_id

DOG_NAMES: Sequence[str] = (
    "毛豆", "年糕", "三花", "小满", "可乐", "布丁", "闪电", "阿黄",
    "奶盖", "汤圆", "饺子", "雪球", "豆包", "旺仔", "小饼干", "霸王龙",
    "奶茶", "皮蛋", "花卷", "土豆", "美式", "芝麻", "红薯", "奥利奥",
)

MOODS: Sequence[str] = (
    "正在闻电线杆", "刚圈完一块地", "想找人打一架", "在追一只蝴蝶",
    "叼着半根香肠", "趴着晒太阳", "对着喷泉发呆", "刚被主人骂了",
    "偷偷挖了个坑", "在等一根火腿肠",
)


def region_seed(center: tuple[float, float], now: float, salt: str = "") -> int:
    day = datetime.fromtimestamp(now).strftime("%Y-%m-%d")
    key = f"{day}|{center[0]:.3f}|{center[1]:.3f}|{salt}"
    return int(hashlib.sha256(key.encode("utf-8")).hexdigest()[:12], 16)


def generate_nearby(center: tuple[float, float], now: float, count: int = config.NEARBY_DOG_COUNT,
                    my_level: int = 1, radius_m: float = config.NEARBY_RADIUS_M) -> List[NearbyDog]:
    rng = random.Random(region_seed(center, now, "dogs"))
    names = rng.sample(list(DOG_NAMES), min(count, len(DOG_NAMES)))
    colors = list(COLOR_IDS)
    rng.shuffle(colors)

    distances = sorted(rng.uniform(45.0, radius_m) for _ in range(count))
    dogs: List[NearbyDog] = []
    for i, name in enumerate(names):
        dist = distances[i]
        brg = rng.uniform(0.0, 360.0)
        lat, lon = destination(center, brg, dist)
        level = max(1, min(30, my_level + rng.choice([-1, 0, 0, 1, 2])))
        dogs.append(NearbyDog(
            id=f"npc_{region_seed(center, now, f'dog{i}')}",
            name=name,
            seed=region_seed(center, now, f"look{i}"),
            color_id=colors[i % len(colors)],
            lat=lat, lon=lon,
            level=level,
            age_days=rng.randint(4, 900),
            urine=rng.choice([0, 1, 2, 3, 3, 4, 5, 5, 6, 7, 8, 10]),
            coins=rng.randint(0, 120),
            distance_m=dist,
            mood=rng.choice(list(MOODS)),
        ))
    return dogs


def is_stale(dogs: Iterable[NearbyDog], center: tuple[float, float], now: float,
             generated_center: tuple[float, float] | None = None,
             generated_day: str = "", threshold_m: float = 400.0) -> bool:
    """附近狗狗是否需要重新生成：换天、走远了、或者压根没有。"""
    dogs = list(dogs)
    if not dogs:
        return True
    today = datetime.fromtimestamp(now).strftime("%Y-%m-%d")
    if generated_day and generated_day != today:
        return True
    if generated_center is not None:
        return haversine_m(generated_center, center) > threshold_m
    return False


def make_incoming(dog: NearbyDog, now: float,
                  ttl_s: float = config.INCOMING_TTL_S) -> IncomingChallenge:
    return IncomingChallenge(id=new_id("ic_"), dog=dog, created_at=now, expires_at=now + ttl_s)


def pick_challenger(dogs: Sequence[NearbyDog], seed: int) -> NearbyDog:
    rng = random.Random(seed)
    # 越近的狗越有可能来挑衅
    weights = [1.0 / max(20.0, dog.distance_m) ** 0.6 for dog in dogs]
    return rng.choices(list(dogs), weights=weights, k=1)[0]


def dog_territory(dog: NearbyDog) -> List[tuple]:
    """为附近的狗生成一块确定性的小领地，让地图上有别人的地盘。"""
    rng = random.Random(dog.seed * 31 + 7)
    center = (dog.lat, dog.lon)
    radius = 22.0 + rng.random() * 16.0
    shape = rng.choice((5, 6, 7, 8))
    pts = []
    for i in range(shape):
        bearing = i * 360.0 / shape + rng.uniform(-8, 8)
        r = radius * (0.7 + rng.random() * 0.6)
        pts.append(destination(center, bearing, r))
    return pts
