"""服务端游戏规则：用户、尿意值、领地、附近的人、决斗结算。

规则实现直接复用客户端同一份 `dogtracks` 代码（几何、尿意账本、决斗公式），
保证"单机模式"和"联机模式"算出来的结果一致。
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import secrets
import sys
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dogtracks import config  # noqa: E402
from dogtracks.duel import make_plan  # noqa: E402
from dogtracks.economy import InsufficientUrine, UrineLedger  # noqa: E402
from dogtracks.geometry import (  # noqa: E402
    circle_polygon,
    closed_loop_ok,
    haversine_m,
    path_length_m,
    polygon_area_m2,
)
from dogtracks.models import (  # noqa: E402
    COLOR_IDS,
    NearbyDog,
    Profile,
    Territory,
    UrineLot,
    level_from_tiles,
    new_id,
)

from .db import Store

Point = Tuple[float, float]

#: 附近的人搜索半径（米）
NEARBY_RADIUS_M = 800.0
#: 位置超过这么久没更新就不再显示
POSITION_TTL_S = 600.0
#: 决斗邀请有效期（秒）
DUEL_TTL_S = 300.0
#: 单块领地面积上限（平方米）
MAX_TERRITORY_AREA_M2 = 2_000_000.0
MAX_TERRITORY_POINTS = 2000
MAX_NAME_LEN = 12


class ApiError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


# ====================================================================== 工具


def now_ts() -> float:
    return time.time()


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def seed_for(user_id: str) -> int:
    return int(hashlib.sha256(user_id.encode("utf-8")).hexdigest()[:8], 16) % 100000


def safe_name(name: Any) -> str:
    text = str(name or "").strip()
    if not text:
        return "小狗" + secrets.token_hex(2).upper()
    return text[:MAX_NAME_LEN]


def safe_color(color: Any) -> str:
    return color if color in COLOR_IDS else random.choice(list(COLOR_IDS))


def _row_to_user(row) -> Dict[str, Any]:
    return dict(row)


# ====================================================================== 用户


def create_user(store: Store, name: Any, color: Any) -> Tuple[Dict[str, Any], str]:
    token = secrets.token_urlsafe(24)
    user_id = new_id("u_")
    created = now_ts()
    store.execute(
        "INSERT INTO users (id, name, color, created_at, coins, token_hash) "
        "VALUES (?, ?, ?, ?, 0, ?)",
        (user_id, safe_name(name), safe_color(color), created, hash_token(token)),
    )
    row = store.query_one("SELECT * FROM users WHERE id = ?", (user_id,))
    return _row_to_user(row), token


def user_by_token(store: Store, token: str) -> Optional[Dict[str, Any]]:
    if not token:
        return None
    row = store.query_one("SELECT * FROM users WHERE token_hash = ?", (hash_token(token),))
    return _row_to_user(row) if row else None


def get_user(store: Store, user_id: str) -> Optional[Dict[str, Any]]:
    row = store.query_one("SELECT * FROM users WHERE id = ?", (user_id,))
    return _row_to_user(row) if row else None


def update_profile(store: Store, user: Dict[str, Any], name: Any, color: Any) -> Dict[str, Any]:
    new_name = safe_name(name) if name is not None else user["name"]
    new_color = safe_color(color) if color is not None else user["color"]
    store.execute("UPDATE users SET name = ?, color = ? WHERE id = ?",
                  (new_name, new_color, user["id"]))
    if new_color != user["color"]:
        store.execute("UPDATE territories SET color = ? WHERE owner_id = ?",
                      (new_color, user["id"]))
    return get_user(store, user["id"]) or user


# ====================================================================== 尿意值


def _load_ledger(store: Store, user: Dict[str, Any], now: float) -> UrineLedger:
    rows = store.query("SELECT * FROM urine_lots WHERE user_id = ?", (user["id"],))
    lots = [UrineLot.from_dict(dict(row)) for row in rows]
    ledger = UrineLedger(lots)
    ledger.settle(now, user["created_at"])
    store.execute("DELETE FROM urine_lots WHERE user_id = ?", (user["id"],))
    if ledger.lots:
        store.executemany(
            "INSERT INTO urine_lots (id, user_id, created_at, expires_at, amount, remaining,"
            " source, week_key) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [(lot.id, user["id"], lot.created_at, lot.expires_at, lot.amount,
              lot.remaining, lot.source, lot.week_key) for lot in ledger.lots],
        )
    return ledger


def urine_summary(store: Store, user: Dict[str, Any], now: float) -> Dict[str, Any]:
    ledger = _load_ledger(store, user, now)
    left, total, _ = ledger.weekly_usage(now)
    return {
        "total": ledger.total(now),
        "weekly_left": left,
        "weekly_total": total,
        "next_expiry": ledger.next_expiry(now),
        "lots": [
            {"id": lot.id, "created_at": lot.created_at, "expires_at": lot.expires_at,
             "amount": lot.amount, "remaining": lot.remaining, "source": lot.source,
             "week_key": lot.week_key}
            for lot in ledger.active_lots(now)
        ],
    }


def consume_urine(store: Store, user: Dict[str, Any], amount: int, now: float) -> None:
    ledger = _load_ledger(store, user, now)
    try:
        ledger.consume(amount, now)
    except InsufficientUrine:
        raise ApiError("尿意值不足，等周日 00:00 再来一泡", 409)
    store.execute("DELETE FROM urine_lots WHERE user_id = ?", (user["id"],))
    if ledger.lots:
        store.executemany(
            "INSERT INTO urine_lots (id, user_id, created_at, expires_at, amount, remaining,"
            " source, week_key) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [(lot.id, user["id"], lot.created_at, lot.expires_at, lot.amount,
              lot.remaining, lot.source, lot.week_key) for lot in ledger.lots],
        )


# ====================================================================== 统计 / 领地


def user_territories(store: Store, user_id: str) -> List[Dict[str, Any]]:
    rows = store.query(
        "SELECT * FROM territories WHERE owner_id = ? ORDER BY created_at DESC", (user_id,)
    )
    return [territory_dict(row) for row in rows]


def territory_dict(row) -> Dict[str, Any]:
    data = dict(row)
    return {
        "id": data["id"],
        "owner_id": data["owner_id"],
        "kind": data["kind"],
        "points": json.loads(data["points"]),
        "area_m2": data["area"],
        "created_at": data["created_at"],
        "color_id": data["color"],
        "owner_name": data.get("owner_name", ""),
    }


def user_stats(store: Store, user: Dict[str, Any], now: float) -> Dict[str, Any]:
    rows = store.query("SELECT COUNT(*) AS n, COALESCE(SUM(area), 0) AS area "
                       "FROM territories WHERE owner_id = ?", (user["id"],))
    tiles = int(rows[0]["n"]) if rows else 0
    area = float(rows[0]["area"]) if rows else 0.0
    urine = urine_summary(store, user, now)
    return {
        "urine": urine["total"],
        "coins": int(user["coins"]),
        "age_days": int(max(0.0, now - user["created_at"]) // 86400),
        "level": level_from_tiles(tiles),
        "tiles": tiles,
        "area": area,
        "movement": float(user.get("session_distance") or 0.0),
        "urine_detail": urine,
    }


def _validate_points(points: Any) -> List[Point]:
    if not isinstance(points, (list, tuple)) or len(points) < 3:
        raise ApiError("轨迹点太少，画不出一个圈")
    if len(points) > MAX_TERRITORY_POINTS:
        raise ApiError("轨迹点太多")
    cleaned: List[Point] = []
    for item in points:
        try:
            lat, lon = float(item[0]), float(item[1])
        except Exception:
            raise ApiError("轨迹坐标格式错误")
        if not (-85.0 <= lat <= 85.0 and -180.0 <= lon <= 180.0):
            raise ApiError("轨迹坐标超出范围")
        cleaned.append((lat, lon))
    total = path_length_m(cleaned)
    ok, reason = closed_loop_ok(cleaned, config.CLOSE_RADIUS_M,
                               config.MIN_LOOP_DISTANCE_M, config.MIN_LOOP_AREA_M2)
    if not ok:
        raise ApiError(reason)
    area = polygon_area_m2(cleaned)
    if area > MAX_TERRITORY_AREA_M2:
        raise ApiError("这块地太大了")
    if total > 50000:
        raise ApiError("轨迹太长")
    return cleaned


def _insert_territory(store: Store, user: Dict[str, Any], kind: str,
                      points: Sequence[Point], now: float) -> Dict[str, Any]:
    area = polygon_area_m2(points)
    territory = Territory(
        id=new_id("t_"), owner_id=user["id"], kind=kind,
        points=[(round(p[0], 7), round(p[1], 7)) for p in points],
        area_m2=area, created_at=now, color_id=user["color"], owner_name=user["name"],
    )
    store.execute(
        "INSERT INTO territories (id, owner_id, kind, points, area, created_at, color) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (territory.id, user["id"], kind, json.dumps(territory.to_dict()["points"]),
         area, now, user["color"]),
    )
    data = territory.to_dict()
    data["owner_name"] = user["name"]
    return data


def create_loop(store: Store, user: Dict[str, Any], points: Any, now: float) -> Dict[str, Any]:
    cleaned = _validate_points(points)
    return _insert_territory(store, user, "loop", cleaned, now)


def create_pee(store: Store, user: Dict[str, Any], lat: Any, lon: Any, now: float) -> Dict[str, Any]:
    try:
        lat_f, lon_f = float(lat), float(lon)
    except Exception:
        raise ApiError("位置不正确")
    if not (-85.0 <= lat_f <= 85.0 and -180.0 <= lon_f <= 180.0):
        raise ApiError("位置超出范围")
    consume_urine(store, user, config.URINE_PER_PEE, now)
    points = circle_polygon((lat_f, lon_f), config.PEE_RADIUS_M, 20)
    return _insert_territory(store, user, "pee", points, now)


# ====================================================================== 位置 / 附近


def apply_fix(store: Store, user: Dict[str, Any], lat: Any, lon: Any,
              accuracy: Any, now: float) -> Dict[str, Any]:
    try:
        lat_f, lon_f = float(lat), float(lon)
        acc = float(accuracy or 5.0)
    except Exception:
        raise ApiError("位置格式错误")
    if not (-85.0 <= lat_f <= 85.0 and -180.0 <= lon_f <= 180.0):
        raise ApiError("位置超出范围")

    movement = float(user.get("session_distance") or 0.0)
    last_lat = user.get("last_move_lat")
    last_lon = user.get("last_move_lon")
    if acc <= 80.0:
        if last_lat is None or last_lon is None:
            last_lat, last_lon = lat_f, lon_f
        else:
            step = haversine_m((last_lat, last_lon), (lat_f, lon_f))
            if step > config.MOVEMENT_MAX_JUMP_M:
                last_lat, last_lon = lat_f, lon_f
            elif step >= config.MOVEMENT_MIN_STEP_M:
                movement += step
                last_lat, last_lon = lat_f, lon_f
    store.execute(
        "UPDATE users SET lat = ?, lon = ?, accuracy = ?, pos_at = ?, "
        "session_distance = ?, last_move_lat = ?, last_move_lon = ? WHERE id = ?",
        (lat_f, lon_f, acc, now, movement, last_lat, last_lon, user["id"]),
    )
    return get_user(store, user["id"]) or user


def reset_session(store: Store, user: Dict[str, Any]) -> Dict[str, Any]:
    store.execute(
        "UPDATE users SET session_distance = 0, last_move_lat = lat, last_move_lon = lon "
        "WHERE id = ?", (user["id"],),
    )
    return get_user(store, user["id"]) or user


def _territories_for(store: Store, user_ids: Sequence[str]) -> Dict[str, List[Dict[str, Any]]]:
    if not user_ids:
        return {}
    placeholders = ",".join("?" for _ in user_ids)
    rows = store.query(
        f"SELECT t.*, u.name AS owner_name FROM territories t "
        f"JOIN users u ON u.id = t.owner_id WHERE t.owner_id IN ({placeholders}) "
        f"ORDER BY t.created_at DESC", tuple(user_ids),
    )
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for row in rows:
        entry = territory_dict(row)
        bucket = grouped.setdefault(entry["owner_id"], [])
        if len(bucket) < 12:
            bucket.append(entry)
    return grouped


def nearby_users(store: Store, user: Dict[str, Any], lat: float, lon: float,
                 now: float) -> List[Dict[str, Any]]:
    rows = store.query(
        "SELECT * FROM users WHERE id != ? AND lat IS NOT NULL AND pos_at IS NOT NULL "
        "AND pos_at > ?", (user["id"], now - POSITION_TTL_S),
    )
    result = []
    for row in rows:
        other = _row_to_user(row)
        distance = haversine_m((lat, lon), (other["lat"], other["lon"]))
        if distance > NEARBY_RADIUS_M:
            continue
        stats = user_stats(store, other, now)
        result.append({
            "id": other["id"],
            "name": other["name"],
            "seed": seed_for(other["id"]),
            "color_id": other["color"],
            "lat": other["lat"],
            "lon": other["lon"],
            "level": stats["level"],
            "age_days": stats["age_days"],
            "urine": stats["urine"],
            "coins": stats["coins"],
            "distance_m": distance,
            "mood": "",
        })
    result.sort(key=lambda item: item["distance_m"])
    return result[:30]


# ====================================================================== 决斗


def _profile(user: Dict[str, Any]) -> Profile:
    return Profile(id=user["id"], name=user["name"], color_id=user["color"],
                   created_at=user["created_at"], coins=int(user["coins"]))


def _dog(user: Dict[str, Any], stats: Dict[str, Any]) -> NearbyDog:
    return NearbyDog(
        id=user["id"], name=user["name"], seed=seed_for(user["id"]),
        color_id=user["color"], lat=float(user.get("lat") or 0.0),
        lon=float(user.get("lon") or 0.0), level=stats["level"],
        age_days=stats["age_days"], urine=stats["urine"], coins=stats["coins"],
    )


def _pending_duel(store: Store, user_id: str) -> Optional[Dict[str, Any]]:
    row = store.query_one(
        "SELECT * FROM duels WHERE status = 'pending' AND (challenger_id = ? OR opponent_id = ?) "
        "ORDER BY created_at DESC LIMIT 1", (user_id, user_id),
    )
    return dict(row) if row else None


def expire_duels(store: Store, now: float) -> None:
    store.execute("UPDATE duels SET status = 'expired' WHERE status = 'pending' AND expires_at <= ?",
                  (now,))


def create_challenge(store: Store, challenger: Dict[str, Any], target_id: str,
                     now: float) -> Dict[str, Any]:
    if not target_id or target_id == challenger["id"]:
        raise ApiError("不能挑战自己")
    target = get_user(store, str(target_id))
    if target is None:
        raise ApiError("对方不存在", 404)
    expire_duels(store, now)
    mine = _pending_duel(store, challenger["id"])
    if mine is not None:
        raise ApiError("已经有一场决斗在等待处理", 409)
    if _pending_duel(store, target["id"]) is not None:
        raise ApiError("对方正在决斗中", 409)
    duel_id = new_id("d_")
    store.execute(
        "INSERT INTO duels (id, challenger_id, opponent_id, status, created_at, expires_at,"
        " challenger_movement) VALUES (?, ?, ?, 'pending', ?, ?, ?)",
        (duel_id, challenger["id"], target["id"], now, now + DUEL_TTL_S,
         float(challenger.get("session_distance") or 0.0)),
    )
    return {
        "duel_id": duel_id,
        "status": "pending",
        "expires_at": now + DUEL_TTL_S,
        "opponent": {
            "id": target["id"], "name": target["name"], "color_id": target["color"],
            "seed": seed_for(target["id"]),
        },
    }


def cancel_challenge(store: Store, user: Dict[str, Any], duel_id: str, now: float) -> Dict[str, Any]:
    row = store.query_one("SELECT * FROM duels WHERE id = ?", (duel_id,))
    if row is None:
        raise ApiError("决斗不存在", 404)
    duel = dict(row)
    if duel["challenger_id"] != user["id"]:
        raise ApiError("只有发起者能取消决斗", 403)
    if duel["status"] != "pending":
        raise ApiError("这场决斗已经结束了", 409)
    store.execute("UPDATE duels SET status = 'cancelled', resolved_at = ? WHERE id = ?",
                  (now, duel_id))
    return {"duel_id": duel_id, "status": "cancelled"}


def respond_challenge(store: Store, user: Dict[str, Any], duel_id: str,
                      accept: bool, now: float) -> Dict[str, Any]:
    row = store.query_one("SELECT * FROM duels WHERE id = ?", (duel_id,))
    if row is None:
        raise ApiError("决斗不存在", 404)
    duel = dict(row)
    if duel["opponent_id"] != user["id"]:
        raise ApiError("这场决斗不是发给你的", 403)
    if duel["status"] != "pending":
        raise ApiError("这场决斗已经结束了", 409)
    if duel["expires_at"] <= now:
        store.execute("UPDATE duels SET status = 'expired' WHERE id = ?", (duel_id,))
        raise ApiError("决斗邀请已过期", 410)

    if not accept:
        store.execute("UPDATE duels SET status = 'declined', resolved_at = ? WHERE id = ?",
                      (now, duel_id))
        return {"duel_id": duel_id, "status": "declined"}

    challenger = get_user(store, duel["challenger_id"])
    if challenger is None:
        raise ApiError("对方账号不存在", 404)
    result = _resolve_duel(store, challenger, user, duel, now)
    store.execute(
        "UPDATE duels SET status = 'accepted', opponent_movement = ?, result = ?, "
        "resolved_at = ? WHERE id = ?",
        (float(user.get("session_distance") or 0.0), json.dumps(result), now, duel_id),
    )
    return {"duel_id": duel_id, "status": "accepted",
            "result": duel_view(result, user["id"], challenger, user)}


def _resolve_duel(store: Store, challenger: Dict[str, Any], opponent: Dict[str, Any],
                  duel: Dict[str, Any], now: float) -> Dict[str, Any]:
    stats_a = user_stats(store, challenger, now)
    stats_b = user_stats(store, opponent, now)
    plan = make_plan(
        _profile(challenger), _dog(opponent, stats_b),
        stats_a["urine"], stats_a["tiles"], now, random.Random(int(now * 1000)),
        movement_m=float(duel.get("challenger_movement") or 0.0),
        their_movement_m=float(opponent.get("session_distance") or 0.0),
    )
    winner_id = challenger["id"] if plan.winner == "me" else opponent["id"]
    store.execute("UPDATE users SET coins = coins + 1 WHERE id = ?", (winner_id,))
    return {
        "a_id": challenger["id"],
        "b_id": opponent["id"],
        "a_name": challenger["name"],
        "b_name": opponent["name"],
        "a_color": challenger["color"],
        "b_color": opponent["color"],
        "winner_id": winner_id,
        "plan": {
            "rounds": [r.to_dict() for r in plan.rounds],
            "my_base_rate": plan.my_base_rate,
            "their_base_rate": plan.their_base_rate,
            "my_rate": plan.my_rate,
            "their_rate": plan.their_rate,
            "bonus_rate": plan.bonus_rate,
            "their_bonus_rate": plan.their_bonus_rate,
            "movement_m": plan.movement_m,
            "their_movement_m": plan.their_movement_m,
            "tiebreak": plan.tiebreak,
            "winner": plan.winner,
            "my_level": plan.my_level,
            "their_level": plan.their_level,
            "my_age": plan.my_age,
            "their_age": plan.their_age,
            "my_urine": plan.my_urine,
            "their_urine": plan.their_urine,
        },
        "decided_at": now,
    }


def _swap_round(round_: Dict[str, Any]) -> Dict[str, Any]:
    winner = round_.get("winner")
    return {
        "key": round_.get("key"),
        "label": round_.get("label"),
        "weight": round_.get("weight"),
        "mine": round_.get("theirs"),
        "theirs": round_.get("mine"),
        "winner": {"me": "them", "them": "me"}.get(winner, winner),
        "bonus_mine": round_.get("bonus_theirs"),
        "bonus_theirs": round_.get("bonus_mine"),
    }


def duel_view(result: Dict[str, Any], viewer_id: str,
              challenger: Dict[str, Any], opponent: Dict[str, Any]) -> Dict[str, Any]:
    plan = result["plan"]
    viewer_is_a = viewer_id == result["a_id"]
    rounds = plan["rounds"] if viewer_is_a else [_swap_round(r) for r in plan["rounds"]]
    if viewer_is_a:
        my_rate, their_rate = plan["my_rate"], plan["their_rate"]
        my_base, their_base = plan["my_base_rate"], plan["their_base_rate"]
        bonus, their_bonus = plan["bonus_rate"], plan["their_bonus_rate"]
        movement, their_movement = plan["movement_m"], plan["their_movement_m"]
        winner = plan["winner"]
    else:
        my_rate, their_rate = plan["their_rate"], plan["my_rate"]
        my_base, their_base = plan["their_base_rate"], plan["my_base_rate"]
        bonus, their_bonus = plan["their_bonus_rate"], plan["bonus_rate"]
        movement, their_movement = plan["their_movement_m"], plan["movement_m"]
        winner = {"me": "them", "them": "me"}.get(plan["winner"], plan["winner"])
    return {
        "rounds": rounds,
        "my_rate": my_rate,
        "their_rate": their_rate,
        "my_base_rate": my_base,
        "their_base_rate": their_base,
        "bonus_rate": bonus,
        "their_bonus_rate": their_bonus,
        "movement_m": movement,
        "their_movement_m": their_movement,
        "winner": winner,
        "tiebreak": plan.get("tiebreak", ""),
        "my_level": plan["my_level"] if viewer_is_a else plan["their_level"],
        "their_level": plan["their_level"] if viewer_is_a else plan["my_level"],
        "my_age": plan["my_age"] if viewer_is_a else plan["their_age"],
        "their_age": plan["their_age"] if viewer_is_a else plan["my_age"],
        "my_urine": plan["my_urine"] if viewer_is_a else plan["their_urine"],
        "their_urine": plan["their_urine"] if viewer_is_a else plan["my_urine"],
        "opponent": {
            "id": (opponent if viewer_is_a else challenger)["id"],
            "name": (opponent if viewer_is_a else challenger)["name"],
            "color_id": (opponent if viewer_is_a else challenger)["color"],
            "seed": seed_for((opponent if viewer_is_a else challenger)["id"]),
        },
    }


def duel_status(store: Store, user: Dict[str, Any], duel_id: str, now: float) -> Dict[str, Any]:
    row = store.query_one("SELECT * FROM duels WHERE id = ?", (duel_id,))
    if row is None:
        raise ApiError("决斗不存在", 404)
    duel = dict(row)
    if user["id"] not in (duel["challenger_id"], duel["opponent_id"]):
        raise ApiError("无权查看这场决斗", 403)
    if duel["status"] == "pending" and duel["expires_at"] <= now:
        store.execute("UPDATE duels SET status = 'expired' WHERE id = ?", (duel_id,))
        duel["status"] = "expired"
    payload = {"duel_id": duel_id, "status": duel["status"],
               "created_at": duel["created_at"], "expires_at": duel["expires_at"]}
    if duel["status"] == "accepted" and duel["result"]:
        result = json.loads(duel["result"])
        challenger = get_user(store, duel["challenger_id"])
        opponent = get_user(store, duel["opponent_id"])
        if challenger and opponent:
            payload["result"] = duel_view(result, user["id"], challenger, opponent)
    return payload


# ====================================================================== 同步


def sync_payload(store: Store, user: Dict[str, Any], now: Optional[float] = None) -> Dict[str, Any]:
    now = now or now_ts()
    user = get_user(store, user["id"]) or user
    stats = user_stats(store, user, now)
    lat = float(user.get("lat") or 0.0)
    lon = float(user.get("lon") or 0.0)
    nearby = nearby_users(store, user, lat, lon, now) if user.get("lat") is not None else []
    grouped = _territories_for(store, [u["id"] for u in nearby])
    for entry in nearby:
        entry["territories"] = grouped.get(entry["id"], [])

    expire_duels(store, now)
    my_territories = user_territories(store, user["id"])
    incoming = []
    rows = store.query(
        "SELECT * FROM duels WHERE opponent_id = ? AND status = 'pending' AND expires_at > ? "
        "ORDER BY created_at DESC", (user["id"], now),
    )
    for row in rows:
        duel = dict(row)
        challenger = get_user(store, duel["challenger_id"])
        if challenger is None:
            continue
        ch_stats = user_stats(store, challenger, now)
        distance = (haversine_m((lat, lon), (challenger["lat"], challenger["lon"]))
                    if challenger.get("lat") is not None else 0.0)
        incoming.append({
            "duel_id": duel["id"],
            "created_at": duel["created_at"],
            "expires_at": duel["expires_at"],
            "from": {
                "id": challenger["id"], "name": challenger["name"],
                "color_id": challenger["color"], "seed": seed_for(challenger["id"]),
                "lat": challenger.get("lat") or 0.0, "lon": challenger.get("lon") or 0.0,
                "level": ch_stats["level"], "age_days": ch_stats["age_days"],
                "urine": ch_stats["urine"], "coins": ch_stats["coins"],
                "distance_m": distance,
            },
        })

    return {
        "server_time": now,
        "user": {
            "id": user["id"], "name": user["name"], "color_id": user["color"],
            "coins": stats["coins"], "level": stats["level"], "tiles": stats["tiles"],
            "area": stats["area"], "age_days": stats["age_days"],
            "urine": stats["urine"], "movement": stats["movement"],
            "created_at": user["created_at"],
        },
        "urine": stats["urine_detail"],
        "territories": my_territories,
        "nearby": nearby,
        "incoming": incoming,
    }
