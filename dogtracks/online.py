"""联机客户端：HTTP API + 决斗结果转换。

只依赖标准库 urllib，桌面 / 安卓都能用。所有方法都是同步的，
UI 层把它们放进后台线程，避免阻塞 Kivy 主循环。
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

from .duel import DuelPlan
from .models import DuelRecord, DuelRound, NearbyDog


class ApiError(Exception):
    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


class OnlineClient:
    def __init__(self, base_url: str, token: str = "", timeout: float = 8.0) -> None:
        base = (base_url or "").strip().rstrip("/")
        if base and not base.startswith(("http://", "https://")):
            base = "http://" + base
        self.base_url = base
        self.token = token
        self.timeout = timeout

    # ------------------------------------------------------------ HTTP
    def _request(self, method: str, path: str, body: Optional[Dict[str, Any]] = None,
                 auth: bool = True) -> Dict[str, Any]:
        if not self.base_url:
            raise ApiError("还没有填写服务器地址")
        data = json.dumps(body or {}, ensure_ascii=False).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base_url + path, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        req.add_header("Accept", "application/json")
        if auth and self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8", "replace")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            message = f"HTTP {exc.code}"
            try:
                payload = json.loads(exc.read().decode("utf-8", "replace"))
                message = payload.get("error") or message
            except Exception:
                pass
            raise ApiError(message, exc.code)
        except urllib.error.URLError as exc:
            raise ApiError(f"连不上服务器：{getattr(exc, 'reason', exc)}")
        except TimeoutError:
            raise ApiError("服务器响应超时")
        except json.JSONDecodeError:
            raise ApiError("服务器返回的不是 JSON")

    # ------------------------------------------------------------ 账号
    def health(self) -> bool:
        try:
            self._request("GET", "/api/health", auth=False)
            return True
        except ApiError:
            return False

    def register(self, name: str, color: str) -> Dict[str, Any]:
        data = self._request("POST", "/api/register", {"name": name, "color": color},
                             auth=False)
        self.token = data.get("token", "")
        return data

    def update_me(self, name: Optional[str] = None, color: Optional[str] = None) -> Dict[str, Any]:
        body: Dict[str, Any] = {}
        if name is not None:
            body["name"] = name
        if color is not None:
            body["color"] = color
        return self._request("PUT", "/api/me", body)

    # ------------------------------------------------------------ 同步 / 定位
    def session_start(self) -> Dict[str, Any]:
        return self._request("POST", "/api/session/start", {})

    def sync(self) -> Dict[str, Any]:
        return self._request("GET", "/api/sync")

    def fix(self, lat: float, lon: float, accuracy: float = 5.0) -> Dict[str, Any]:
        return self._request("POST", "/api/fix",
                             {"lat": lat, "lon": lon, "accuracy": accuracy})

    # ------------------------------------------------------------ 领地
    def push_territory(self, points: List) -> Dict[str, Any]:
        return self._request("POST", "/api/territory",
                             {"kind": "loop", "points": points})

    def pee(self, lat: float, lon: float) -> Dict[str, Any]:
        return self._request("POST", "/api/pee", {"lat": lat, "lon": lon})

    # ------------------------------------------------------------ 决斗
    def challenge(self, target_id: str) -> Dict[str, Any]:
        return self._request("POST", "/api/duel/challenge", {"target_id": target_id})

    def respond(self, duel_id: str, accept: bool) -> Dict[str, Any]:
        return self._request("POST", "/api/duel/respond",
                             {"duel_id": duel_id, "accept": bool(accept)})

    def duel_status(self, duel_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/api/duel/{duel_id}")

    def cancel_duel(self, duel_id: str) -> Dict[str, Any]:
        return self._request("POST", "/api/duel/cancel", {"duel_id": duel_id})


# ====================================================================== 转换


def plan_from_payload(payload: Dict[str, Any]) -> DuelPlan:
    """把服务器返回的决斗结果转成界面用的 DuelPlan。"""
    rounds = [
        DuelRound(
            key=item.get("key", ""), label=item.get("label", ""),
            weight=float(item.get("weight", 0.0)),
            mine=float(item.get("mine", 0.0)), theirs=float(item.get("theirs", 0.0)),
            winner=item.get("winner", "tie"),
            bonus_mine=float(item.get("bonus_mine", 0.0)),
            bonus_theirs=float(item.get("bonus_theirs", 0.0)),
        )
        for item in payload.get("rounds", [])
    ]
    plan = DuelPlan(
        rounds=rounds,
        my_base_rate=float(payload.get("my_base_rate", 50.0)),
        their_base_rate=float(payload.get("their_base_rate", 50.0)),
        my_rate=float(payload.get("my_rate", 50.0)),
        their_rate=float(payload.get("their_rate", 50.0)),
        bonus_rate=float(payload.get("bonus_rate", 0.0)),
        their_bonus_rate=float(payload.get("their_bonus_rate", 0.0)),
        movement_m=float(payload.get("movement_m", 0.0)),
        their_movement_m=float(payload.get("their_movement_m", 0.0)),
        winner=payload.get("winner", "tie"),
        tiebreak=payload.get("tiebreak", ""),
        my_level=int(payload.get("my_level", 1)),
        their_level=int(payload.get("their_level", 1)),
        my_age=int(payload.get("my_age", 0)),
        their_age=int(payload.get("their_age", 0)),
        my_urine=int(payload.get("my_urine", 0)),
        their_urine=int(payload.get("their_urine", 0)),
    )
    plan.my_points = sum(round_.bonus_mine for round_ in rounds)
    plan.their_points = sum(round_.bonus_theirs for round_ in rounds)
    return plan


def record_from_payload(payload: Dict[str, Any], plan: DuelPlan,
                        dog: NearbyDog) -> DuelRecord:
    return DuelRecord(
        opponent_id=dog.id, opponent_name=dog.name, opponent_color=dog.color_id,
        opponent_seed=dog.seed, my_base_rate=plan.my_base_rate,
        bonus_rate=plan.bonus_rate, movement_m=plan.movement_m,
        my_rate=plan.my_rate, their_rate=plan.their_rate,
        winner=plan.winner, tiebreak=plan.tiebreak, rounds=list(plan.rounds),
    )


def dog_from_opponent(info: Dict[str, Any], plan: DuelPlan) -> NearbyDog:
    return NearbyDog(
        id=info.get("id", "opponent"),
        name=info.get("name", "对手"),
        seed=int(info.get("seed") or 0),
        color_id=info.get("color_id", "blue"),
        lat=float(info.get("lat") or 0.0), lon=float(info.get("lon") or 0.0),
        level=plan.their_level, age_days=plan.their_age,
        urine=plan.their_urine, coins=0,
    )
