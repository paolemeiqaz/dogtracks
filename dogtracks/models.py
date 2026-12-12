"""数据模型：用户、领地、尿意批次、决斗记录、附近狗狗。

全部可以用 to_dict()/from_dict() 与 JSON 互转，字段变更时请同步 storage 的版本迁移。
"""

from __future__ import annotations

import math
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import config
from .geometry import polygon_area_m2, polygon_centroid

Point = Tuple[float, float]

#: 三原色 + 三间色。id 只做稳定引用，颜色值集中在 theme.py
COLOR_IDS = ("red", "yellow", "blue", "orange", "green", "purple")


def new_id(prefix: str = "") -> str:
    u = uuid.uuid4().hex[:12]
    return f"{prefix}{u}" if prefix else u


def _round_pt(p: Sequence[float]) -> List[float]:
    return [round(float(p[0]), 7), round(float(p[1]), 7)]


@dataclass
class Profile:
    id: str = field(default_factory=lambda: new_id("dog_"))
    name: str = "小汪"
    color_id: str = "red"
    created_at: float = field(default_factory=time.time)
    coins: int = 0
    location_mode: str = "gnss"          # gnss(北斗) / sim
    map_mode: str = "auto"               # auto / hand(手绘) / tile(在线瓦片)
    achievements: List[str] = field(default_factory=list)
    stats: Dict[str, float] = field(default_factory=lambda: {
        "loops": 0, "pees": 0, "distance_m": 0.0, "duel_wins": 0,
        "duel_losses": 0, "coins_earned": 0, "runs": 0,
    })
    last_seen: float = field(default_factory=time.time)
    server_url: str = ""                 # 联机服务器地址；为空表示单机
    token: str = ""                      # 服务器发的登录令牌

    # ------------------------------------------------------------ 派生属性
    @property
    def age_days(self) -> float:
        return max(0.0, (time.time() - self.created_at) / 86400.0)

    def age_days_at(self, now: float) -> float:
        return max(0.0, (now - self.created_at) / 86400.0)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id, "name": self.name, "color_id": self.color_id,
            "created_at": self.created_at, "coins": self.coins,
            "location_mode": self.location_mode, "map_mode": self.map_mode,
            "achievements": list(self.achievements), "stats": dict(self.stats),
            "last_seen": self.last_seen, "server_url": self.server_url,
            "token": self.token,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Profile":
        p = cls()
        p.id = d.get("id", p.id)
        p.name = d.get("name", p.name)
        p.color_id = d.get("color_id", p.color_id)
        p.created_at = float(d.get("created_at", p.created_at))
        p.coins = int(d.get("coins", 0))
        p.location_mode = d.get("location_mode", "gnss")
        p.map_mode = d.get("map_mode", "auto")
        p.achievements = list(d.get("achievements") or [])
        stats = dict(p.stats)
        stats.update(d.get("stats") or {})
        p.stats = stats
        p.last_seen = float(d.get("last_seen", p.last_seen))
        p.server_url = d.get("server_url", "")
        p.token = d.get("token", "")
        return p


@dataclass
class Territory:
    id: str = field(default_factory=lambda: new_id("t_"))
    owner_id: str = ""
    kind: str = "loop"                    # loop(跑圈) / pee(撒尿)
    points: List[Point] = field(default_factory=list)
    area_m2: float = 0.0
    created_at: float = field(default_factory=time.time)
    color_id: str = "red"
    owner_name: str = ""

    @classmethod
    def from_loop(cls, owner: Profile, points: Sequence[Point], now: Optional[float] = None) -> "Territory":
        pts = [(float(p[0]), float(p[1])) for p in points]
        return cls(
            owner_id=owner.id, kind="loop", points=pts,
            area_m2=polygon_area_m2(pts), created_at=now or time.time(),
            color_id=owner.color_id, owner_name=owner.name,
        )

    @classmethod
    def from_pee(cls, owner: Profile, center: Point, now: Optional[float] = None,
                 radius_m: float = config.PEE_RADIUS_M) -> "Territory":
        from .geometry import circle_polygon

        pts = circle_polygon(center, radius_m, 20)
        return cls(
            owner_id=owner.id, kind="pee", points=pts,
            area_m2=polygon_area_m2(pts), created_at=now or time.time(),
            color_id=owner.color_id, owner_name=owner.name,
        )

    @property
    def center(self) -> Point:
        return polygon_centroid(self.points)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id, "owner_id": self.owner_id, "kind": self.kind,
            "points": [_round_pt(p) for p in self.points],
            "area_m2": round(self.area_m2, 1), "created_at": self.created_at,
            "color_id": self.color_id, "owner_name": self.owner_name,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Territory":
        return cls(
            id=d.get("id") or new_id("t_"),
            owner_id=d.get("owner_id", ""),
            kind=d.get("kind", "loop"),
            points=[(float(p[0]), float(p[1])) for p in d.get("points", [])],
            area_m2=float(d.get("area_m2", 0.0)),
            created_at=float(d.get("created_at", time.time())),
            color_id=d.get("color_id", "red"),
            owner_name=d.get("owner_name", ""),
        )


@dataclass
class UrineLot:
    """一批尿意值。每一批独立计时，7 天后整批过期删除。"""

    id: str = field(default_factory=lambda: new_id("u_"))
    created_at: float = field(default_factory=time.time)
    expires_at: float = 0.0
    amount: int = config.WEEKLY_URINE
    remaining: int = config.WEEKLY_URINE
    source: str = "weekly"                # weekly / bonus
    week_key: str = ""                    # 例如 2026-12-13

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id, "created_at": self.created_at, "expires_at": self.expires_at,
            "amount": self.amount, "remaining": self.remaining,
            "source": self.source, "week_key": self.week_key,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "UrineLot":
        amount = int(d.get("amount", 0))
        return cls(
            id=d.get("id") or new_id("u_"),
            created_at=float(d.get("created_at", 0.0)),
            expires_at=float(d.get("expires_at", 0.0)),
            amount=amount,
            remaining=int(d.get("remaining", amount)),
            source=d.get("source", "weekly"),
            week_key=d.get("week_key", ""),
        )


@dataclass
class DuelRound:
    key: str
    label: str
    weight: float
    mine: float
    theirs: float
    winner: str            # me / them / tie
    bonus_mine: float
    bonus_theirs: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "key": self.key, "label": self.label, "weight": self.weight,
            "mine": self.mine, "theirs": self.theirs, "winner": self.winner,
            "bonus_mine": self.bonus_mine, "bonus_theirs": self.bonus_theirs,
        }


@dataclass
class DuelRecord:
    id: str = field(default_factory=lambda: new_id("d_"))
    created_at: float = field(default_factory=time.time)
    opponent_id: str = ""
    opponent_name: str = ""
    opponent_color: str = "red"
    opponent_seed: int = 0
    my_base_rate: float = 50.0
    bonus_rate: float = 0.0
    movement_m: float = 0.0
    my_rate: float = 50.0
    their_rate: float = 50.0
    winner: str = "tie"           # me / them / tie
    tiebreak: str = ""
    rounds: List[DuelRound] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id, "created_at": self.created_at,
            "opponent_id": self.opponent_id, "opponent_name": self.opponent_name,
            "opponent_color": self.opponent_color, "opponent_seed": self.opponent_seed,
            "my_base_rate": self.my_base_rate, "bonus_rate": self.bonus_rate,
            "movement_m": self.movement_m,
            "my_rate": self.my_rate, "their_rate": self.their_rate,
            "winner": self.winner, "tiebreak": self.tiebreak,
            "rounds": [r.to_dict() for r in self.rounds],
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "DuelRecord":
        rec = cls(
            id=d.get("id") or new_id("d_"),
            created_at=float(d.get("created_at", time.time())),
            opponent_id=d.get("opponent_id", ""),
            opponent_name=d.get("opponent_name", ""),
            opponent_color=d.get("opponent_color", "red"),
            opponent_seed=int(d.get("opponent_seed", 0)),
            my_base_rate=float(d.get("my_base_rate", d.get("my_rate", 50.0))),
            bonus_rate=float(d.get("bonus_rate", 0.0)),
            movement_m=float(d.get("movement_m", 0.0)),
            my_rate=float(d.get("my_rate", 50.0)),
            their_rate=float(d.get("their_rate", 50.0)),
            winner=d.get("winner", "tie"),
            tiebreak=d.get("tiebreak", ""),
        )
        rec.rounds = [
            DuelRound(
                key=r.get("key", ""), label=r.get("label", ""),
                weight=float(r.get("weight", 0.0)), mine=float(r.get("mine", 0.0)),
                theirs=float(r.get("theirs", 0.0)), winner=r.get("winner", "tie"),
                bonus_mine=float(r.get("bonus_mine", 0.0)),
                bonus_theirs=float(r.get("bonus_theirs", 0.0)),
            )
            for r in d.get("rounds") or []
        ]
        return rec


@dataclass
class NearbyDog:
    id: str
    name: str
    seed: int
    color_id: str
    lat: float
    lon: float
    level: int
    age_days: int
    urine: int
    coins: int
    distance_m: float = 0.0
    mood: str = ""

    @property
    def pos(self) -> Point:
        return (self.lat, self.lon)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id, "name": self.name, "seed": self.seed,
            "color_id": self.color_id, "lat": self.lat, "lon": self.lon,
            "level": self.level, "age_days": self.age_days,
            "urine": self.urine, "coins": self.coins,
            "distance_m": self.distance_m, "mood": self.mood,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "NearbyDog":
        return cls(
            id=d["id"], name=d["name"], seed=int(d["seed"]),
            color_id=d.get("color_id", "blue"), lat=float(d["lat"]), lon=float(d["lon"]),
            level=int(d.get("level", 1)), age_days=int(d.get("age_days", 1)),
            urine=int(d.get("urine", 0)), coins=int(d.get("coins", 0)),
            distance_m=float(d.get("distance_m", 0.0)), mood=d.get("mood", ""),
        )


@dataclass
class IncomingChallenge:
    id: str
    dog: NearbyDog
    created_at: float
    expires_at: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id, "dog": self.dog.to_dict(),
            "created_at": self.created_at, "expires_at": self.expires_at,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "IncomingChallenge":
        return cls(
            id=d["id"], dog=NearbyDog.from_dict(d["dog"]),
            created_at=float(d["created_at"]), expires_at=float(d["expires_at"]),
        )


def level_from_tiles(tile_count: int, per_level: int = config.TILES_PER_LEVEL) -> int:
    """等级 = 圈地数量 / 10，小数向上取整；至少 1 级（注册即是一只狗）。"""
    if tile_count <= 0:
        return 1
    return max(1, math.ceil(tile_count / float(per_level)))


def level_progress(tile_count: int, per_level: int = config.TILES_PER_LEVEL) -> Tuple[int, int]:
    """返回 (当前级内已圈数量, 升级所需数量)。"""
    lvl = level_from_tiles(tile_count, per_level)
    base = (lvl - 1) * per_level
    return tile_count - base, per_level
