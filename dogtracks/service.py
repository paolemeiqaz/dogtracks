"""游戏服务：把存档、尿意账本、领地、决斗、附近狗狗粘起来。

界面层只跟 GameService 打交道：
    service.refresh() / service.add_loop() / service.pee() / service.duel_with() ...
状态变化通过 on_change 回调通知界面刷新。
"""

from __future__ import annotations

import random
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from . import config, social
from .duel import DuelPlan, make_plan
from .economy import InsufficientUrine, UrineLedger, expiry_countdown_text
from .geometry import fmt_area, haversine_m, path_length_m, polygon_centroid, simplify_path
from .models import (
    COLOR_IDS,
    DuelRecord,
    IncomingChallenge,
    NearbyDog,
    Profile,
    Territory,
    UrineLot,
    level_from_tiles,
    level_progress,
)
from .online import ApiError, OnlineClient
from .storage import Store

#: 没有定位时的默认坐标：北京·奥林匹克森林公园（跑步圣地）
DEFAULT_CENTER: Tuple[float, float] = (40.0169, 116.3906)

Event = str


class GameError(Exception):
    """可以展示给用户的业务错误。"""


ACHIEVEMENTS: Sequence[Tuple[str, str, str]] = (
    ("first_turf", "首块领地", "圈下人生第一块地"),
    ("loop5", "圈地达人", "累计跑圈 5 次"),
    ("lv5", "五级汪", "狗狗等级达到 5 级"),
    ("win1", "初战告捷", "赢下 1 场决斗"),
    ("win5", "决斗之王", "赢下 5 场决斗"),
    ("run5k", "长跑健将", "累计奔跑 5 公里"),
    ("age30", "资深汪", "注册满 30 天"),
    ("pee10", "标记大师", "累计撒尿 10 次"),
)
ACHIEVEMENT_MAP = {aid: (title, desc) for aid, title, desc in ACHIEVEMENTS}


class GameService:
    def __init__(self, store: Optional[Store] = None) -> None:
        self.store = store or Store()
        self.store.load()
        self._listeners: Dict[Event, List[Callable[..., None]]] = {}
        self.notices: List[Dict[str, Any]] = []
        self.fix: Optional[Dict[str, Any]] = None
        #: 本次打开 App 后累计移动距离（决斗规则 4：每 1 米 +0.1% 胜率）
        self.session_distance_m: float = 0.0
        self._last_move_pos: Optional[Tuple[float, float]] = None
        self.territories: List[Territory] = []
        self.duels: List[DuelRecord] = []
        self.dogs: List[NearbyDog] = []
        self.nearby_territories: Dict[str, List[Dict[str, Any]]] = {}
        self.dogs_meta: Dict[str, Any] = {}
        self.incoming: Optional[IncomingChallenge] = None
        self.profile: Profile
        self.ledger: UrineLedger
        self._load()

        # ---- 联机 ----
        self.online_client: Optional[OnlineClient] = None
        self.dispatcher: Optional[Callable[[Callable[[], None]], None]] = None
        self.pending_duel: Optional[Dict[str, Any]] = None
        self._syncing = False
        self._last_fix_push = 0.0
        self._online_ready = False

        self.refresh(save=False)
        if self.profile.server_url and self.profile.token:
            self.online_client = OnlineClient(self.profile.server_url, self.profile.token)

    # ------------------------------------------------------------ 载入
    def _load(self) -> None:
        data = self.store.data
        raw_profile = data.get("profile")
        if raw_profile:
            self.profile = Profile.from_dict(raw_profile)
        else:
            self.profile = Profile(
                name="小汪",
                color_id=random.choice(list(COLOR_IDS)),
            )
            self._push_notice("欢迎来到小狗撒尿，先跑一圈圈块地吧", "welcome")
        self.ledger = UrineLedger.from_dict(data.get("urine"))
        self.territories = [Territory.from_dict(t) for t in data.get("territories") or []]
        self.duels = [DuelRecord.from_dict(d) for d in data.get("duels") or []]
        self.dogs = [NearbyDog.from_dict(d) for d in data.get("dogs") or []]
        self.dogs_meta = dict(data.get("dogs_meta") or {})
        incoming = data.get("incoming")
        self.incoming = IncomingChallenge.from_dict(incoming) if incoming else None
        self.fix = data.get("fix") or None

    # ------------------------------------------------------------ 事件
    def on(self, event: Event, callback: Callable[..., None]) -> None:
        self._listeners.setdefault(event, []).append(callback)

    def off(self, event: Event, callback: Callable[..., None]) -> None:
        cbs = self._listeners.get(event) or []
        if callback in cbs:
            cbs.remove(callback)

    def emit(self, event: Event, *args: Any, **kwargs: Any) -> None:
        for cb in list(self._listeners.get(event) or []):
            try:
                cb(*args, **kwargs)
            except Exception:  # 界面回调不该拖垮游戏状态
                pass

    def _push_notice(self, text: str, kind: str = "info") -> None:
        self.notices.append({"text": text, "kind": kind, "ts": time.time()})

    def pop_notices(self) -> List[Dict[str, Any]]:
        items, self.notices = self.notices, []
        return items

    # ------------------------------------------------------------ 存档
    def save(self) -> None:
        self.store.data.update({
            "profile": self.profile.to_dict(),
            "urine": self.ledger.to_dict(),
            "territories": [t.to_dict() for t in self.territories],
            "duels": [d.to_dict() for d in self.duels[-50:]],
            "dogs": [d.to_dict() for d in self.dogs],
            "dogs_meta": self.dogs_meta,
            "incoming": self.incoming.to_dict() if self.incoming else None,
            "fix": self.fix,
            "meta": dict(self.store.data.get("meta") or {}, last_seen=time.time()),
        })
        self.store.save()
        self.emit("changed")

    def reset(self) -> None:
        self.store.reset()
        self._load()
        self.notices = []
        self.fix = None
        self.session_distance_m = 0.0
        self._last_move_pos = None
        self.online_client = None
        self.pending_duel = None
        self.refresh(save=True)
        self.emit("changed")

    # ============================================================ 联机
    @property
    def is_online(self) -> bool:
        return self.online_client is not None and self._online_ready

    def set_dispatcher(self, dispatcher: Callable[[Callable[[], None]], None]) -> None:
        """由 UI 层注入：把后台线程的结果切回主线程。"""
        self.dispatcher = dispatcher

    def _ui(self, callback: Optional[Callable], *args: Any) -> None:
        if callback is None:
            return
        if self.dispatcher is not None:
            self.dispatcher(lambda: callback(*args))
        else:
            callback(*args)

    def _bg(self, work: Callable[[], Any], on_ok: Optional[Callable] = None,
            on_err: Optional[Callable] = None) -> None:
        def runner():
            try:
                result = work()
            except Exception as exc:
                message = getattr(exc, "message", None) or str(exc)
                self._ui(on_err, message)
            else:
                self._ui(on_ok, result)

        threading.Thread(target=runner, daemon=True).start()

    def _replace_from_sync(self, sync: Dict[str, Any]) -> None:
        """把服务器的权威状态合并进本地。"""
        if not sync:
            return
        user = sync.get("user") or {}
        if user:
            self.profile.id = user.get("id", self.profile.id)
            self.profile.name = user.get("name", self.profile.name)
            self.profile.color_id = user.get("color_id", self.profile.color_id)
            self.profile.coins = int(user.get("coins", self.profile.coins))
            self.profile.created_at = float(user.get("created_at", self.profile.created_at))
            self.session_distance_m = float(user.get("movement", self.session_distance_m))

        urine = sync.get("urine") or {}
        if "lots" in urine:
            self.ledger = UrineLedger([UrineLot.from_dict(item) for item in urine["lots"]])

        if "territories" in sync:
            self.territories = [Territory.from_dict(item) for item in sync["territories"]]

        if "nearby" in sync:
            dogs = []
            self.nearby_territories = {}
            for item in sync["nearby"]:
                try:
                    dogs.append(NearbyDog.from_dict(item))
                    self.nearby_territories[item.get("id", "")] = item.get("territories") or []
                except Exception:
                    continue
            self.dogs = dogs

        incoming = sync.get("incoming") or []
        previous_id = self.incoming.id if self.incoming else None
        if incoming:
            item = incoming[0]
            try:
                dog = NearbyDog.from_dict(item["from"])
                self.incoming = IncomingChallenge(
                    id=item.get("duel_id", ""), dog=dog,
                    created_at=float(item.get("created_at", time.time())),
                    expires_at=float(item.get("expires_at", time.time() + 300)),
                )
                if self.incoming.id != previous_id:
                    self._push_notice(f"{dog.name} 向你发起了决斗！", "challenge")
            except Exception:
                self.incoming = None
        else:
            self.incoming = None

        self._check_achievements()
        self.save()
        self.emit("online_sync")

    def connect_online(self, url: str, on_done: Optional[Callable] = None) -> None:
        """连接服务器：有 token 就续用，否则注册一个新账号。"""
        url = (url or "").strip()

        def work():
            client = OnlineClient(url, token=self.profile.token)
            data = None
            if client.token:
                try:
                    data = client.sync()
                except ApiError as exc:
                    if exc.status == 401:
                        client.token = ""
                    else:
                        raise
            if data is None:
                data = client.register(self.profile.name, self.profile.color_id)
            return client, data

        def ok(result):
            client, data = result
            self.online_client = client
            self._online_ready = True
            self.profile.server_url = client.base_url
            self.profile.token = client.token
            self._replace_from_sync(data.get("sync") or {})
            # 服务器时间才是权威的"打开 App 后的移动距离"起点
            try:
                client.session_start()
            except ApiError:
                pass
            self.save()
            self.emit("online")
            self._push_notice("已连接服务器，附近都是真人玩家了", "success")
            self._ui(on_done, True, "已连接")

        def err(message: str):
            self._online_ready = False
            self.online_client = None
            self._ui(on_done, False, message)

        self._bg(work, ok, err)

    def disconnect_online(self, on_done: Optional[Callable] = None) -> None:
        self.online_client = None
        self._online_ready = False
        self.pending_duel = None
        self.profile.server_url = ""
        self.profile.token = ""
        self.save()
        self.emit("online")
        self._ui(on_done, True, "已断开")

    def reconnect_online(self) -> None:
        if self.profile.server_url and self.profile.token and not self.is_online:
            self.connect_online(self.profile.server_url)

    def sync_online(self, on_done: Optional[Callable] = None) -> None:
        if not self.is_online or self._syncing:
            return
        client = self.online_client
        self._syncing = True

        def work():
            return client.sync()

        def ok(data):
            self._syncing = False
            self._replace_from_sync(data.get("sync") or {})
            self._ui(on_done, True, "ok")

        def err(message):
            self._syncing = False
            self._ui(on_done, False, message)

        self._bg(work, ok, err)

    def push_fix_async(self, fix: Dict[str, Any]) -> None:
        if not self.is_online:
            return
        now = time.time()
        if now - self._last_fix_push < 4.0:
            return
        self._last_fix_push = now
        client = self.online_client
        lat, lon = float(fix["lat"]), float(fix["lon"])
        accuracy = float(fix.get("accuracy") or 5.0)

        def work():
            return client.fix(lat, lon, accuracy)

        def ok(data):
            self._replace_from_sync(data.get("sync") or {})

        self._bg(work, ok, lambda _msg: None)

    def push_loop_online(self, points: Sequence[Tuple[float, float]],
                         on_done: Optional[Callable] = None) -> None:
        if not self.is_online:
            self._ui(on_done, False, "未连接服务器")
            return
        client = self.online_client
        payload = [[round(float(p[0]), 7), round(float(p[1]), 7)] for p in points]

        def work():
            return client.push_territory(payload)

        def ok(data):
            self._replace_from_sync(data.get("sync") or {})
            self._ui(on_done, True, data.get("territory"))

        def err(message):
            self._ui(on_done, False, message)

        self._bg(work, ok, err)

    def pee_online(self, lat: float, lon: float, on_done: Optional[Callable] = None) -> None:
        if not self.is_online:
            self._ui(on_done, False, "未连接服务器")
            return
        client = self.online_client

        def work():
            return client.pee(lat, lon)

        def ok(data):
            self._replace_from_sync(data.get("sync") or {})
            self._ui(on_done, True, data.get("territory"))

        def err(message):
            self._ui(on_done, False, message)

        self._bg(work, ok, err)

    def challenge_online(self, dog: NearbyDog, on_done: Optional[Callable] = None) -> None:
        if not self.is_online:
            self._ui(on_done, False, "未连接服务器")
            return
        client = self.online_client

        def work():
            return client.challenge(dog.id)

        def ok(data):
            duel = data.get("duel") or {}
            self.pending_duel = duel
            self._ui(on_done, True, duel)

        def err(message):
            self._ui(on_done, False, message)

        self._bg(work, ok, err)

    def respond_online(self, accept: bool, on_done: Optional[Callable] = None) -> None:
        if not self.is_online:
            self._ui(on_done, False, "未连接服务器")
            return
        duel_id = self.incoming.id if self.incoming else ""
        if not duel_id:
            self._ui(on_done, False, "没有待处理的决斗")
            return
        client = self.online_client

        def work():
            return client.respond(duel_id, accept)

        def ok(data):
            self._replace_from_sync(data.get("sync") or {})
            self.incoming = None
            self.emit("incoming")
            self._ui(on_done, True, data.get("duel") or {})

        def err(message):
            self._ui(on_done, False, message)

        self._bg(work, ok, err)

    def poll_duel_online(self, duel_id: str, on_done: Optional[Callable] = None) -> None:
        if not self.is_online:
            return
        client = self.online_client

        def work():
            return client.duel_status(duel_id)

        def ok(data):
            self._ui(on_done, True, data.get("duel") or {})

        def err(message):
            self._ui(on_done, False, message)

        self._bg(work, ok, err)

    def cancel_duel_online(self, duel_id: str, on_done: Optional[Callable] = None) -> None:
        if not self.is_online:
            self._ui(on_done, False, "未连接服务器")
            return
        client = self.online_client

        def work():
            return client.cancel_duel(duel_id)

        def ok(data):
            self.pending_duel = None
            self._ui(on_done, True, data.get("duel") or {})

        def err(message):
            self._ui(on_done, False, message)

        self._bg(work, ok, err)

    # ------------------------------------------------------------ 定时结算
    def refresh(self, now: Optional[float] = None, save: bool = True) -> None:
        now = now if now is not None else time.time()
        if self.is_online:
            # 联机模式：尿意值、等级、附近的人全部以服务器为准
            self._check_achievements()
            if save:
                self.save()
            return
        before = self.ledger.total(now)
        granted, expired = self.ledger.settle(now, self.profile.created_at)
        if granted:
            self._push_notice(f"本周尿意值 +{granted}，记得用掉", "urine")
        if expired:
            self._push_notice(f"{expired} 点尿意值过期了", "warn")
        self._ensure_dogs(now)
        self._expire_incoming(now)
        self._check_achievements()
        if save:
            self.save()
        if self.ledger.total(now) != before:
            self.emit("urine_changed")

    # ------------------------------------------------------------ 附近狗狗
    def current_center(self) -> Tuple[float, float]:
        if self.fix:
            return (float(self.fix["lat"]), float(self.fix["lon"]))
        if self.dogs_meta.get("lat") is not None:
            return (float(self.dogs_meta["lat"]), float(self.dogs_meta["lon"]))
        if self.territories:
            return polygon_centroid(self.territories[-1].points)
        return DEFAULT_CENTER

    def _ensure_dogs(self, now: float) -> None:
        if self.is_online:
            return
        center = self.current_center()
        generated_center = None
        if self.dogs_meta.get("lat") is not None:
            generated_center = (float(self.dogs_meta["lat"]), float(self.dogs_meta["lon"]))
        if social.is_stale(self.dogs, center, now, generated_center,
                           str(self.dogs_meta.get("day") or ""), threshold_m=350.0):
            self.dogs = social.generate_nearby(center, now, config.NEARBY_DOG_COUNT,
                                               my_level=self.my_level)
            self.dogs_meta = {
                "lat": center[0], "lon": center[1],
                "day": time.strftime("%Y-%m-%d", time.localtime(now)),
                "generated_at": now,
            }

    def nearby_dogs(self, now: Optional[float] = None) -> List[NearbyDog]:
        now = now if now is not None else time.time()
        center = self.current_center()
        for dog in self.dogs:
            dog.distance_m = haversine_m(center, dog.pos)
        if self.dogs:
            self.dogs.sort(key=lambda d: d.distance_m)
        return self.dogs

    # ------------------------------------------------------------ 定位
    def set_fix(self, lat: float, lon: float, accuracy: float = 5.0,
                source: str = "gnss", now: Optional[float] = None) -> None:
        now = now if now is not None else time.time()
        lat, lon = float(lat), float(lon)
        if accuracy is None or accuracy <= 80.0:
            self._accumulate_movement(lat, lon)
        self.fix = {"lat": lat, "lon": lon, "accuracy": float(accuracy),
                    "source": source, "ts": now}
        self.emit("fix", self.fix)
        if self.is_online:
            self.push_fix_async(self.fix)

    def _accumulate_movement(self, lat: float, lon: float) -> None:
        """统计"打开软件后的移动距离"，用于决斗的跑步加成。"""
        pos = (lat, lon)
        if self._last_move_pos is None:
            self._last_move_pos = pos
            return
        step = haversine_m(self._last_move_pos, pos)
        if step > config.MOVEMENT_MAX_JUMP_M:
            # 瞬移（切城市、定位跳点）不累计，重新锚定
            self._last_move_pos = pos
            return
        if step >= config.MOVEMENT_MIN_STEP_M:
            self.session_distance_m += step
            self._last_move_pos = pos

    def movement_m(self) -> float:
        return self.session_distance_m

    # ------------------------------------------------------------ 统计
    @property
    def my_tiles(self) -> int:
        return len(self.territories)

    @property
    def my_level(self) -> int:
        return level_from_tiles(self.my_tiles)

    @property
    def my_area(self) -> float:
        return sum(t.area_m2 for t in self.territories)

    def my_age_days(self, now: Optional[float] = None) -> int:
        now = now if now is not None else time.time()
        return int(self.profile.age_days_at(now))

    def my_urine(self, now: Optional[float] = None) -> int:
        now = now if now is not None else time.time()
        return self.ledger.total(now)

    def stats(self, now: Optional[float] = None) -> Dict[str, Any]:
        now = now if now is not None else time.time()
        left, total, expires = self.ledger.weekly_usage(now)
        in_level, per_level = level_progress(self.my_tiles)
        return {
            "urine": self.my_urine(now),
            "urine_week_left": left,
            "urine_week_total": total,
            "urine_expiry_text": expiry_countdown_text(self.ledger.next_expiry(now), now),
            "coins": self.profile.coins,
            "age_days": self.my_age_days(now),
            "level": self.my_level,
            "tiles": self.my_tiles,
            "area": self.my_area,
            "level_in": in_level,
            "level_need": per_level,
            "color_id": self.profile.color_id,
            "name": self.profile.name,
            "movement_m": self.session_distance_m,
            "movement_bonus": round(self.session_distance_m * config.DUEL_BONUS_PER_METER, 1),
        }

    # ------------------------------------------------------------ 领地
    def add_loop(self, points: Sequence[Tuple[float, float]], now: Optional[float] = None) -> Territory:
        if self.is_online:
            raise GameError("联机模式请通过服务器保存领地")
        now = now if now is not None else time.time()
        pts = simplify_path([(float(p[0]), float(p[1])) for p in points], config.SIMPLIFY_TOLERANCE_M)
        if len(pts) < 3:
            raise GameError("轨迹太短，画不出一个圈")
        territory = Territory.from_loop(self.profile, pts, now)
        before_level = self.my_level
        self.territories.append(territory)
        self.profile.stats["loops"] = self.profile.stats.get("loops", 0) + 1
        self.profile.stats["runs"] = self.profile.stats.get("runs", 0) + 1
        self.profile.stats["distance_m"] = self.profile.stats.get("distance_m", 0.0) + path_length_m(pts)
        self._push_notice(f"圈地成功：{fmt_area(territory.area_m2)}", "success")
        if self.my_level > before_level:
            self._push_notice(f"升级啦！狗狗等级 Lv.{self.my_level}", "levelup")
            self.emit("levelup", self.my_level)
        self._check_achievements()
        self.save()
        self.emit("territory", territory)
        return territory

    def record_run(self, distance_m: float) -> None:
        """记录一次没有闭合的跑步里程（仍算运动量，但不产生领地）。"""
        self.profile.stats["runs"] = self.profile.stats.get("runs", 0) + 1
        self.profile.stats["distance_m"] = self.profile.stats.get("distance_m", 0.0) + distance_m
        self._check_achievements()
        self.save()

    def pee(self, now: Optional[float] = None) -> Territory:
        if self.is_online:
            raise GameError("联机模式请通过服务器撒尿")
        now = now if now is not None else time.time()
        if self.ledger.total(now) < config.URINE_PER_PEE:
            raise InsufficientUrine("尿意值不足，等周日 00:00 再来一泡")
        center = self.current_center()
        self.ledger.consume(config.URINE_PER_PEE, now)
        territory = Territory.from_pee(self.profile, center, now)
        before_level = self.my_level
        self.territories.append(territory)
        self.profile.stats["pees"] = self.profile.stats.get("pees", 0) + 1
        self._push_notice("撒尿标记成功，这块地归你了（尿意值 -1）", "success")
        if self.my_level > before_level:
            self._push_notice(f"升级啦！狗狗等级 Lv.{self.my_level}", "levelup")
        self._check_achievements()
        self.save()
        self.emit("territory", territory)
        return territory

    # ------------------------------------------------------------ 决斗
    def duel_with(self, dog: NearbyDog, now: Optional[float] = None,
                  rng: Optional[random.Random] = None) -> Tuple[DuelPlan, DuelRecord]:
        if self.is_online:
            raise GameError("联机模式请通过服务器发起决斗")
        now = now if now is not None else time.time()
        plan = make_plan(self.profile, dog, self.my_urine(now), self.my_tiles, now, rng,
                         movement_m=self.session_distance_m)
        record = DuelRecord(
            opponent_id=dog.id, opponent_name=dog.name, opponent_color=dog.color_id,
            opponent_seed=dog.seed,
            my_base_rate=plan.my_base_rate, bonus_rate=plan.bonus_rate,
            movement_m=plan.movement_m,
            my_rate=plan.my_rate, their_rate=plan.their_rate,
            winner=plan.winner, tiebreak=plan.tiebreak, rounds=list(plan.rounds),
            created_at=now,
        )
        self.duels.append(record)
        if plan.winner == "me":
            self.profile.coins += config.DUEL_COIN_REWARD
            self.profile.stats["duel_wins"] = self.profile.stats.get("duel_wins", 0) + 1
            self.profile.stats["coins_earned"] = self.profile.stats.get("coins_earned", 0) + config.DUEL_COIN_REWARD
            self._push_notice(f"赢了！+{config.DUEL_COIN_REWARD} 枚硬币", "success")
        else:
            self.profile.stats["duel_losses"] = self.profile.stats.get("duel_losses", 0) + 1
            self._push_notice("这局输了，明天再战", "warn")
        self._check_achievements()
        self.save()
        self.emit("duel", record)
        return plan, record

    # ------------------------------------------------------------ 被挑战
    def _expire_incoming(self, now: float) -> None:
        if self.incoming and self.incoming.expires_at <= now:
            self.incoming = None
            self.emit("incoming")

    def maybe_challenge(self, now: Optional[float] = None, force: bool = False) -> Optional[IncomingChallenge]:
        if self.is_online:
            # 联机时由服务器下发真人挑战
            return self.incoming
        now = now if now is not None else time.time()
        if self.incoming:
            return self.incoming
        meta = self.store.data.get("meta") or {}
        last = float(meta.get("last_challenge_check", 0.0))
        if not force and now - last < config.INCOMING_CHECK_INTERVAL_S:
            return None
        meta["last_challenge_check"] = now
        self.store.data["meta"] = meta
        if not self.dogs:
            return None
        roll = random.Random(int(now // 60)).random() if not force else 0.0
        if not force and roll > config.INCOMING_CHALLENGE_CHANCE:
            self.save()
            return None
        dog = social.pick_challenger(self.dogs, int(now // 60))
        self.incoming = social.make_incoming(dog, now)
        self._push_notice(f"{dog.name} 向你发起了决斗！", "challenge")
        self.save()
        self.emit("incoming_challenge", self.incoming)
        return self.incoming

    def respond_incoming(self, accept: bool, now: Optional[float] = None) -> Optional[Tuple[DuelPlan, DuelRecord]]:
        if self.is_online:
            return None
        now = now if now is not None else time.time()
        challenge = self.incoming
        self.incoming = None
        self.emit("incoming")
        if challenge is None:
            return None
        if not accept:
            self._push_notice("你选择了忍让，但你的狗在龇牙", "info")
            self.save()
            return None
        dog = challenge.dog
        if dog not in self.dogs:
            self.dogs.append(dog)
        return self.duel_with(dog, now)

    # ------------------------------------------------------------ 个人设置
    def _push_me_online(self) -> None:
        if not self.is_online:
            return
        client = self.online_client
        name, color = self.profile.name, self.profile.color_id

        def work():
            return client.update_me(name=name, color=color)

        def ok(data):
            self._replace_from_sync((data or {}).get("sync") or {})

        self._bg(work, ok, lambda _msg: None)

    def set_color(self, color_id: str) -> None:
        if color_id not in COLOR_IDS:
            raise GameError("未知颜色")
        self.profile.color_id = color_id
        for t in self.territories:
            t.color_id = color_id
        self.save()
        self.emit("profile")
        self._push_me_online()

    def rename(self, name: str) -> None:
        name = (name or "").strip()
        if not name:
            raise GameError("名字不能为空")
        self.profile.name = name[:12]
        for t in self.territories:
            t.owner_name = self.profile.name
        self.save()
        self.emit("profile")
        self._push_me_online()

    def set_location_mode(self, mode: str) -> None:
        self.profile.location_mode = mode
        self.save()
        self.emit("profile")

    def set_map_mode(self, mode: str) -> None:
        self.profile.map_mode = mode
        self.save()
        self.emit("profile")

    # ------------------------------------------------------------ 成就
    def _check_achievements(self) -> None:
        stats = self.profile.stats
        level = self.my_level
        age = self.profile.age_days
        conditions = {
            "first_turf": self.my_tiles >= 1,
            "loop5": stats.get("loops", 0) >= 5,
            "lv5": level >= 5,
            "win1": stats.get("duel_wins", 0) >= 1,
            "win5": stats.get("duel_wins", 0) >= 5,
            "run5k": stats.get("distance_m", 0.0) >= 5000.0,
            "age30": age >= 30.0,
            "pee10": stats.get("pees", 0) >= 10,
        }
        for aid, ok in conditions.items():
            if ok and aid not in self.profile.achievements:
                self.profile.achievements.append(aid)
                title = ACHIEVEMENT_MAP.get(aid, (aid, ""))[0]
                self._push_notice(f"解锁成就「{title}」", "achievement")
