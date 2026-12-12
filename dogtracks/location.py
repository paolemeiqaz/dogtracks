"""定位来源。

* AndroidGnssProvider —— 安卓 GNSS（含北斗 BDS 星座）定位，走系统 LocationManager；
* BeidouHttpProvider —— 可配置的北斗位置服务 HTTP 接口（如千寻位置、企业北斗平台）；
* SimulatedWalker    —— 桌面/无 GPS 环境下的模拟遛狗轨迹，也用于演示跑步圈地。

三者接口一致：start(callback) 后持续回调 dict(
    lat, lon, accuracy, source, satellites, ts
)，直到 stop()。
"""

from __future__ import annotations

import json
import math
import random
import sys
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple

from . import config
from .geometry import destination, haversine_m, path_length_m

Fix = Dict[str, object]
FixCallback = Callable[[Fix], None]


class LocationProvider:
    label = "定位"

    def start(self, callback: FixCallback) -> None:  # pragma: no cover - 平台相关
        raise NotImplementedError

    def stop(self) -> None:  # pragma: no cover
        pass

    def poll(self, now: Optional[float] = None) -> None:
        """部分实现（模拟器）由外部时钟驱动。"""

    @property
    def running(self) -> bool:
        return False

    def status(self) -> str:
        return self.label


# ====================================================================== 模拟


def make_demo_route(center: Tuple[float, float], radius_m: float = 42.0,
                    points: int = 9) -> List[Tuple[float, float]]:
    """生成一圈形状自然的演示路线（不规则圆，方便圈地）。"""
    rng = random.Random(int(center[0] * 1e5) ^ int(center[1] * 1e5))
    route = []
    for i in range(points):
        bearing = i * 360.0 / points
        r = radius_m * (0.82 + rng.random() * 0.36)
        route.append(destination(center, bearing, r))
    route.append(route[0])
    return route


class SimulatedWalker(LocationProvider):
    """沿着一条路线匀速"跑"，并叠加一点点定位噪声。"""

    label = "模拟定位"

    def __init__(self, center: Tuple[float, float] = (40.0169, 116.3906)) -> None:
        self.center = center
        self._callback: Optional[FixCallback] = None
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._route = make_demo_route(center)
        self._route_len = path_length_m(self._route)
        self._distance = 0.0
        self._speed = 3.4
        self._noise = 2.0
        self._running = False
        self.mode = "idle"       # idle / run
        self.speed_factor = 1.0

    # ------------------------------------------------------------ 生命周期
    def start(self, callback: FixCallback) -> None:
        self._callback = callback
        self._running = True
        self._emit(0.0)
        self._thread = threading.Thread(target=self._loop, name="sim-gps", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._running = False
        if self._thread:
            self._thread.join(timeout=1.0)
            self._thread = None

    @property
    def running(self) -> bool:
        return self._running

    def status(self) -> str:
        return "模拟 GPS · ±2m"

    def _loop(self) -> None:
        last = time.time()
        while not self._stop.is_set():
            time.sleep(0.5)
            now = time.time()
            dt = min(1.5, now - last)
            last = now
            self._advance(dt)
            self._emit(dt)

    # ------------------------------------------------------------ 轨迹
    def begin_run(self) -> None:
        with self._lock:
            self._distance = 0.0
            self.mode = "run"

    def end_run(self) -> None:
        with self._lock:
            self.mode = "idle"

    def teleport(self, lat: float, lon: float) -> None:
        with self._lock:
            self.center = (lat, lon)

    def _point_at(self, distance: float) -> Tuple[float, float]:
        route = self._route
        left = distance % max(1.0, self._route_len)
        for i in range(len(route) - 1):
            seg = haversine_m(route[i], route[i + 1])
            if left <= seg:
                brg = 0.0
                from .geometry import bearing_deg

                brg = bearing_deg(route[i], route[i + 1])
                return destination(route[i], brg, left)
            left -= seg
        return route[0]

    def _advance(self, dt: float) -> None:
        with self._lock:
            if self.mode == "run":
                self._distance += self._speed * self.speed_factor * dt
            else:
                # 待机时在起点附近小幅游走
                self._distance += 0.25 * dt

    def _emit(self, dt: float) -> None:
        if not self._callback:
            return
        with self._lock:
            distance = self._distance
            mode = self.mode
        base = self._point_at(distance) if mode == "run" else self.center
        lat, lon = base
        if self._noise:
            lat, lon = destination(base, random.uniform(0, 360), random.uniform(0, self._noise))
        fix: Fix = {
            "lat": lat,
            "lon": lon,
            "accuracy": max(1.5, self._noise * 1.5),
            "source": "sim",
            "satellites": 12,
            "ts": time.time(),
        }
        try:
            self._callback(fix)
        except Exception:
            pass


# ====================================================================== 安卓 GNSS


class AndroidGnssProvider(LocationProvider):
    """通过安卓 LocationManager 获取 GNSS 定位（GPS/北斗/GLONASS 等混合解算）。"""

    label = "北斗 / GNSS"

    def __init__(self) -> None:
        self._callback: Optional[FixCallback] = None
        self._listener = None
        self._manager = None
        self._running = False
        self._satellites = 0
        self._last_error = ""

    def status(self) -> str:
        if self._last_error:
            return f"GNSS 不可用：{self._last_error}"
        return f"北斗 / GNSS · {self._satellites} 星" if self._satellites else "北斗 / GNSS"

    def start(self, callback: FixCallback) -> None:
        self._callback = callback
        try:
            from android.permissions import Permission, request_permissions  # type: ignore

            request_permissions([Permission.ACCESS_FINE_LOCATION, Permission.ACCESS_COARSE_LOCATION])
        except Exception:
            pass
        try:
            from jnius import PythonJavaClass, autoclass, cast, java_method  # type: ignore

            Context = autoclass("android.content.Context")
            activity = autoclass("org.kivy.android.PythonActivity").mActivity
            self._manager = activity.getSystemService(Context.LOCATION_SERVICE)

            class _Listener(PythonJavaClass):
                __javainterfaces__ = ["android/location/LocationListener"]
                __javacontext__ = "app"

                def __init__(self, provider):
                    super().__init__()
                    self.provider = provider

                @java_method("(Landroid/location/Location;)V")
                def onLocationChanged(self, location):
                    try:
                        extras = location.getExtras()
                        sats = extras.getInt("satellites") if extras is not None else 0
                        self.provider._satellites = int(sats or 0)
                        self.provider._emit(
                            float(location.getLatitude()),
                            float(location.getLongitude()),
                            float(location.getAccuracy() or 5.0),
                        )
                    except Exception:
                        pass

                @java_method("(Ljava/lang/String;)V")
                def onProviderEnabled(self, provider):
                    pass

                @java_method("(Ljava/lang/String;)V")
                def onProviderDisabled(self, provider):
                    pass

                @java_method("(Ljava/lang/String;ILandroid/os/Bundle;)V")
                def onStatusChanged(self, provider, status, extras):
                    pass

            self._listener = cast("android/location/LocationListener", _Listener(self))
            self._manager.requestLocationUpdates("gps", 1000, 1.0, self._listener)
            self._running = True
            last = self._manager.getLastKnownLocation("gps")
            if last is not None:
                self._emit(float(last.getLatitude()), float(last.getLongitude()),
                           float(last.getAccuracy() or 8.0))
        except Exception as exc:  # pragma: no cover - 只在安卓触发
            self._last_error = f"{type(exc).__name__}: {exc}"
            self._running = False

    def _emit(self, lat: float, lon: float, accuracy: float) -> None:
        if not self._callback:
            return
        self._callback({
            "lat": lat, "lon": lon, "accuracy": accuracy, "source": "gnss",
            "satellites": self._satellites, "ts": time.time(),
        })

    def stop(self) -> None:
        try:
            if self._manager and self._listener:
                self._manager.removeUpdates(self._listener)
        except Exception:
            pass
        self._running = False


# ====================================================================== 北斗 HTTP


class BeidouHttpProvider(LocationProvider):
    """对接可配置的北斗位置服务 HTTP 接口。

    接口只需返回 JSON，且包含 lat/lng（或 latitude/longitude）字段即可；
    例如企业级北斗平台、千寻位置 FindCM 网关等的二次封装。
    """

    label = "北斗位置服务"

    def __init__(self, url: str, token: str = "", interval: float = 3.0) -> None:
        self.url = url
        self.token = token
        self.interval = interval
        self._callback: Optional[FixCallback] = None
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._running = False
        self._last_error = ""

    def status(self) -> str:
        if self._last_error:
            return f"北斗服务异常：{self._last_error}"
        return "北斗位置服务（HTTP）"

    def start(self, callback: FixCallback) -> None:
        self._callback = callback
        self._running = True
        self._thread = threading.Thread(target=self._loop, name="beidou-http", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._running = False

    def _loop(self) -> None:
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        while not self._stop.is_set():
            try:
                import requests  # 延迟导入：桌面离线环境不装也能启动

                resp = requests.get(self.url, headers=headers, timeout=6)
                resp.raise_for_status()
                data = resp.json()
                lat = data.get("lat", data.get("latitude"))
                lon = data.get("lng", data.get("lon", data.get("longitude")))
                if lat is None or lon is None:
                    raise ValueError("接口返回缺少 lat/lng")
                if self._callback:
                    self._callback({
                        "lat": float(lat), "lon": float(lon),
                        "accuracy": float(data.get("accuracy", 5.0)),
                        "source": "beidou", "satellites": int(data.get("satellites", 0)),
                        "ts": time.time(),
                    })
                self._last_error = ""
            except Exception as exc:
                self._last_error = f"{type(exc).__name__}"
            self._stop.wait(self.interval)


class IosGpsProvider(LocationProvider):
    """iOS 定位：通过 plyer 的 gps 接口调用 CoreLocation。

    plyer 在 iOS 上的实现依赖 kivy-ios 打进工程的桥接；如果不可用，
    `start()` 会返回失败，App 会自动退回模拟定位（不影响其它功能）。
    真机发布前请在 Info.plist 里补 NSLocationWhenInUseUsageDescription。
    """

    label = "iOS 定位"

    def __init__(self) -> None:
        self._callback: Optional[FixCallback] = None
        self._gps = None
        self._running = False
        self._last_error = ""

    def status(self) -> str:
        if self._last_error:
            return f"iOS 定位不可用：{self._last_error}"
        return "iOS 定位（CoreLocation）"

    def start(self, callback: FixCallback) -> None:
        self._callback = callback
        try:
            from plyer import gps  # type: ignore

            self._gps = gps
            gps.configure(on_location=self._on_location, on_status=self._on_status)
            gps.start(minTime=1000, minDistance=1)
            self._running = True
        except Exception as exc:  # 没有桥接/没权限时安全降级
            self._last_error = f"{type(exc).__name__}: {exc}"
            self._running = False

    def _on_location(self, **kwargs) -> None:
        if not self._callback:
            return
        try:
            self._callback({
                "lat": float(kwargs.get("lat")),
                "lon": float(kwargs.get("lon")),
                "accuracy": float(kwargs.get("accuracy") or 8.0),
                "source": "gnss",
                "satellites": int(kwargs.get("satellites") or 0),
                "ts": time.time(),
            })
        except Exception:
            pass

    def _on_status(self, stype: str, status: str) -> None:
        if status == "disabled":
            self._last_error = "定位服务被关闭"

    def stop(self) -> None:
        try:
            if self._gps is not None:
                self._gps.stop()
        except Exception:
            pass
        self._running = False


def provider_for(mode: str, settings: Optional[Dict] = None) -> LocationProvider:
    """按设置创建定位来源。"""
    settings = settings or {}
    if mode == "beidou" and settings.get("beidou_url"):
        return BeidouHttpProvider(settings["beidou_url"], settings.get("beidou_token", ""))
    if mode == "gnss":
        if sys.platform == "ios":
            return IosGpsProvider()
        try:
            import android  # noqa: F401

            return AndroidGnssProvider()
        except Exception:
            return SimulatedWalker()
    return SimulatedWalker()
