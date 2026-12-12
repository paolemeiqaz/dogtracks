"""跑步记录：轨迹采集、闭合判定、结果封装。

与界面解耦，方便单元测试；界面只负责把定位点喂进来。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

from . import config
from .geometry import (
    closed_loop_ok,
    fmt_area,
    fmt_distance,
    haversine_m,
    loop_close_error,
    path_length_m,
    polygon_area_m2,
    simplify_path,
)

Point = Tuple[float, float]


@dataclass
class RunResult:
    ok: bool = False
    reason: str = ""
    points: List[Point] = field(default_factory=list)
    distance_m: float = 0.0
    area_m2: float = 0.0
    error_m: float = 0.0
    duration_s: float = 0.0
    self_crossing: bool = False


class RunSession:
    """一次跑步。"""

    def __init__(self, close_radius: float = config.CLOSE_RADIUS_M,
                 min_distance: float = config.MIN_LOOP_DISTANCE_M,
                 min_area: float = config.MIN_LOOP_AREA_M2) -> None:
        self.close_radius = close_radius
        self.min_distance = min_distance
        self.min_area = min_area
        self.points: List[Point] = []
        self.started_at: Optional[float] = None
        self.finished_at: Optional[float] = None
        self.paused_at: Optional[float] = None
        self.paused_total: float = 0.0
        self.max_speed_mps: float = 0.0

    # ------------------------------------------------------------ 状态
    @property
    def running(self) -> bool:
        return (self.started_at is not None and self.finished_at is None
                and self.paused_at is None)

    @property
    def active(self) -> bool:
        return self.started_at is not None and self.finished_at is None

    @property
    def paused(self) -> bool:
        return self.paused_at is not None

    def start(self, now: Optional[float] = None) -> None:
        self.started_at = now if now is not None else time.time()
        self.finished_at = None
        self.points = []
        self.paused_at = None
        self.paused_total = 0.0

    def pause(self, now: Optional[float] = None) -> None:
        if self.running:
            self.paused_at = now if now is not None else time.time()

    def resume(self, now: Optional[float] = None) -> None:
        if self.paused_at is not None:
            now = now if now is not None else time.time()
            self.paused_total += now - self.paused_at
            self.paused_at = None

    def duration(self, now: Optional[float] = None) -> float:
        if self.started_at is None:
            return 0.0
        now = now if now is not None else time.time()
        end = self.finished_at if self.finished_at is not None else (self.paused_at or now)
        return max(0.0, end - self.started_at - self.paused_total)

    @property
    def distance_m(self) -> float:
        return path_length_m(self.points)

    @property
    def close_error_m(self) -> float:
        return loop_close_error(self.points)

    def pace_text(self, now: Optional[float] = None) -> str:
        dist = self.distance_m
        dur = self.duration(now)
        if dist < 5 or dur < 1:
            return "--'--\""
        sec_per_km = dur / (dist / 1000.0)
        m, s = divmod(int(sec_per_km), 60)
        return f"{m}'{s:02d}\""

    # ------------------------------------------------------------ 轨迹
    def add_fix(self, lat: float, lon: float, now: Optional[float] = None,
                accuracy: float = 5.0) -> bool:
        """加入一个定位点。返回是否真的记录（过滤原地抖动与低精度点）。"""
        if not self.running:
            return False
        if accuracy and accuracy > 80.0:
            return False
        p = (float(lat), float(lon))
        if self.points:
            last = self.points[-1]
            d = haversine_m(last, p)
            if d < 1.2:
                return False
            if d > 120.0:  # 瞬移，多半是定位漂移
                return False
            now = now if now is not None else time.time()
            dt = max(1e-3, now - (self.started_at + self.paused_total))
            self.max_speed_mps = max(self.max_speed_mps, d / max(1.0, dt))
        self.points.append(p)
        return True

    # ------------------------------------------------------------ 闭合
    def hint(self, now: Optional[float] = None) -> str:
        if not self.points:
            return "开始奔跑，绕一圈回到这里"
        if self.distance_m < self.min_distance:
            return f"再跑 {fmt_distance(self.min_distance - self.distance_m)} 就能圈地"
        err = self.close_error_m
        if err <= self.close_radius:
            return "就在起点附近，可以闭合啦"
        return f"距起点 {fmt_distance(err)}，跑回起点即可闭合"

    def evaluate(self, now: Optional[float] = None) -> RunResult:
        now = now if now is not None else time.time()
        points = list(self.points)
        result = RunResult(
            points=points,
            distance_m=path_length_m(points),
            area_m2=polygon_area_m2(points),
            error_m=loop_close_error(points),
            duration_s=self.duration(now),
        )
        ok, reason = closed_loop_ok(points, self.close_radius, self.min_distance, self.min_area)
        result.ok = ok
        result.reason = reason
        return result

    def finish(self, now: Optional[float] = None) -> RunResult:
        now = now if now is not None else time.time()
        self.finished_at = now
        result = self.evaluate(now)
        if result.ok:
            simplified = simplify_path(result.points, config.SIMPLIFY_TOLERANCE_M)
            if len(simplified) >= 3:
                result.points = simplified
                result.area_m2 = polygon_area_m2(simplified)
        return result

    def abort(self, now: Optional[float] = None) -> None:
        self.finished_at = now if now is not None else time.time()
