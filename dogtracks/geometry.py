"""地理计算：距离、投影、面积、轨迹抽稀、闭合判定。

全部为纯 Python 实现（不依赖 numpy），坐标一律用 (lat, lon) 元组，纬度在前。
"""

from __future__ import annotations

import math
from typing import Iterable, List, Sequence, Tuple

EARTH_R_M = 6378137.0
Point = Tuple[float, float]

# --------------------------------------------------------------------- 基础


def haversine_m(a: Point, b: Point) -> float:
    """两点球面距离（米）。"""
    lat1, lon1 = a
    lat2, lon2 = b
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_R_M * math.asin(min(1.0, math.sqrt(h)))


def bearing_deg(a: Point, b: Point) -> float:
    """从 a 指向 b 的方位角（0=正北，顺时针）。"""
    lat1, lat2 = math.radians(a[0]), math.radians(b[0])
    dl = math.radians(b[1] - a[1])
    x = math.sin(dl) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360.0) % 360.0


def destination(origin: Point, bearing: float, distance_m: float) -> Point:
    """从 origin 沿 bearing 走 distance_m 米后的坐标。"""
    lat1, lon1 = math.radians(origin[0]), math.radians(origin[1])
    brg = math.radians(bearing)
    ang = distance_m / EARTH_R_M
    lat2 = math.asin(math.sin(lat1) * math.cos(ang) + math.cos(lat1) * math.sin(ang) * math.cos(brg))
    lon2 = lon1 + math.atan2(
        math.sin(brg) * math.sin(ang) * math.cos(lat1),
        math.cos(ang) - math.sin(lat1) * math.sin(lat2),
    )
    return (math.degrees(lat2), (math.degrees(lon2) + 540.0) % 360.0 - 180.0)


def midpoint(a: Point, b: Point) -> Point:
    return ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)


# --------------------------------------------------------------------- 投影


def mercator_xy(p: Point) -> Tuple[float, float]:
    """Web 墨卡托（米），x 向东、y 向北。"""
    lat, lon = p
    lat = max(-85.0, min(85.0, lat))
    x = EARTH_R_M * math.radians(lon)
    y = EARTH_R_M * math.log(math.tan(math.pi / 4.0 + math.radians(lat) / 2.0))
    return x, y


def mercator_ll(x: float, y: float) -> Point:
    lon = math.degrees(x / EARTH_R_M)
    lat = math.degrees(2.0 * math.atan(math.exp(y / EARTH_R_M)) - math.pi / 2.0)
    return lat, lon


def local_xy(points: Sequence[Point], anchor: Point | None = None) -> List[Tuple[float, float]]:
    """以 anchor（默认质心）为原点的等距投影（米），适合百米级多边形。"""
    if not points:
        return []
    if anchor is None:
        anchor = (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))
    lat0 = math.radians(anchor[0])
    k = EARTH_R_M * math.cos(lat0) * math.pi / 180.0
    my = EARTH_R_M * math.pi / 180.0
    return [((p[1] - anchor[1]) * k, (p[0] - anchor[0]) * my) for p in points]


def polygon_area_m2(points: Sequence[Point]) -> float:
    """鞋带公式求面积（平方米）。点顺序无所谓，结果取绝对值。"""
    if len(points) < 3:
        return 0.0
    xy = local_xy(points)
    s = 0.0
    n = len(xy)
    for i in range(n):
        x1, y1 = xy[i]
        x2, y2 = xy[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


def polygon_centroid(points: Sequence[Point]) -> Point:
    if not points:
        return (0.0, 0.0)
    if len(points) < 3:
        return (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))
    xy = local_xy(points)
    area = 0.0
    cx = cy = 0.0
    n = len(xy)
    for i in range(n):
        x1, y1 = xy[i]
        x2, y2 = xy[(i + 1) % n]
        cross = x1 * y2 - x2 * y1
        area += cross
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross
    if abs(area) < 1e-9:
        return polygon_centroid_simple(points)
    area *= 0.5
    cx /= 6.0 * area
    cy /= 6.0 * area
    lat0 = sum(p[0] for p in points) / len(points)
    lon0 = sum(p[1] for p in points) / len(points)
    k = EARTH_R_M * math.cos(math.radians(lat0)) * math.pi / 180.0
    my = EARTH_R_M * math.pi / 180.0
    return (lat0 + cy / my, lon0 + cx / k)


def polygon_centroid_simple(points: Sequence[Point]) -> Point:
    return (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))


def point_in_polygon(p: Point, poly: Sequence[Point]) -> bool:
    """射线法，投影到本地平面后判断。"""
    if len(poly) < 3:
        return False
    anchor = polygon_centroid_simple(poly)
    px, py = local_xy([p], anchor)[0]
    pts = local_xy(poly, anchor)
    inside = False
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        if (y1 > py) != (y2 > py):
            xin = x1 + (py - y1) * (x2 - x1) / (y2 - y1)
            if px < xin:
                inside = not inside
    return inside


def circle_polygon(center: Point, radius_m: float, segments: int = 24) -> List[Point]:
    return [destination(center, i * 360.0 / segments, radius_m) for i in range(segments)]


# --------------------------------------------------------------------- 轨迹


def path_length_m(points: Sequence[Point]) -> float:
    return sum(haversine_m(points[i], points[i + 1]) for i in range(len(points) - 1))


def simplify_path(points: Sequence[Point], tolerance_m: float = 2.5) -> List[Point]:
    """Douglas-Peucker 抽稀，返回保留点（首尾必留）。"""
    if len(points) <= 2:
        return list(points)
    anchor = polygon_centroid_simple(points)
    xy = local_xy(points, anchor)
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    tol2 = tolerance_m * tolerance_m
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        x1, y1 = xy[i]
        x2, y2 = xy[j]
        dx, dy = x2 - x1, y2 - y1
        norm = dx * dx + dy * dy
        best, best_i = -1.0, -1
        for k in range(i + 1, j):
            x, y = xy[k]
            if norm <= 1e-12:
                d2 = (x - x1) ** 2 + (y - y1) ** 2
            else:
                t = ((x - x1) * dx + (y - y1) * dy) / norm
                t = max(0.0, min(1.0, t))
                px, py = x1 + t * dx, y1 + t * dy
                d2 = (x - px) ** 2 + (y - py) ** 2
            if d2 > best:
                best, best_i = d2, k
        if best > tol2 and best_i > 0:
            keep[best_i] = True
            stack.append((i, best_i))
            stack.append((best_i, j))
    return [p for p, k in zip(points, keep) if k]


def segments_cross(a1: Point, a2: Point, b1: Point, b2: Point) -> bool:
    def orient(p: Point, q: Point, r: Point) -> float:
        return (q[1] - p[1]) * (r[0] - p[0]) - (q[0] - p[0]) * (r[1] - p[1])

    o1, o2 = orient(a1, a2, b1), orient(a1, a2, b2)
    o3, o4 = orient(b1, b2, a1), orient(b1, b2, a2)
    return (o1 > 0) != (o2 > 0) and (o3 > 0) != (o4 > 0)


def has_self_intersection(poly: Sequence[Point]) -> bool:
    n = len(poly)
    if n < 4:
        return False
    for i in range(n):
        a1, a2 = poly[i], poly[(i + 1) % n]
        for j in range(i + 2, n):
            if (j + 1) % n == i:
                continue
            if segments_cross(a1, a2, poly[j], poly[(j + 1) % n]):
                return True
    return False


# --------------------------------------------------------------------- 规则


def loop_close_error(points: Sequence[Point]) -> float:
    """当前轨迹末端到起点的误差（米）。空轨迹返回 0。"""
    if len(points) < 2:
        return 0.0
    return haversine_m(points[0], points[-1])


def closed_loop_ok(points: Sequence[Point], radius_m: float = 10.0, min_distance_m: float = 60.0,
                   min_area_m2: float = 30.0) -> Tuple[bool, str]:
    """判断是否构成一次合法圈地，返回 (是否成功, 说明)。"""
    if len(points) < 4:
        return False, "轨迹点太少，再跑两步"
    total = path_length_m(points)
    if total < min_distance_m:
        return False, "跑的距离还不够，多绕一小圈"
    err = loop_close_error(points)
    if err > radius_m:
        return False, "还没回到起点"
    area = polygon_area_m2(points)
    if area < min_area_m2:
        return False, "圈子太小啦，跑开一点再回来"
    return True, "闭合成功"


# --------------------------------------------------------------------- 格式化


def fmt_distance(m: float) -> str:
    if m < 1000:
        return f"{m:.0f} m"
    return f"{m / 1000.0:.2f} km"


def fmt_area(m2: float) -> str:
    if m2 < 10000:
        return f"{m2:.0f} ㎡"
    return f"{m2 / 10000.0:.2f} 公顷"


def fmt_duration(seconds: float) -> str:
    seconds = int(max(0, seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"
