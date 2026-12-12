"""应用装配：Root 布局、页面切换、定位、弹窗与全局提示。"""

from __future__ import annotations

import hashlib
import os
from typing import Dict, Optional

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Rectangle
from kivy.metrics import dp
from kivy.properties import ObjectProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.widget import Widget

from . import theme
from .components import DogRow
from .fonts import register_fonts
from .overlays import Dialog, TargetSheet, WaitingOverlay
from .screens.duel import DuelScreen
from .screens.home import HomeScreen
from .screens.map import MapScreen
from .screens.mine import MineScreen
from .screens.run import RunScreen
from .widgets import NavBar, TextField, ToastLayer, make_label, make_para
from .. import config
from ..duel import make_plan
from ..location import provider_for
from ..models import NearbyDog, level_from_tiles
from ..online import dog_from_opponent, plan_from_payload, record_from_payload
from ..service import ACHIEVEMENT_MAP, GameError, GameService


class Root(FloatLayout):
    def __init__(self, service: GameService, **kwargs):
        super().__init__(**kwargs)
        self.service = service
        self.current = "home"
        self.screens: Dict[str, Widget] = {}
        self.run_screen: Optional[RunScreen] = None
        self._provider_started = False
        self._waiting_overlay: Optional[WaitingOverlay] = None
        self._waiting_duel_id: Optional[str] = None
        self._waiting_event = None
        service.set_dispatcher(lambda fn: Clock.schedule_once(lambda _dt: fn(), 0))
        service.on("online", lambda *_: self._on_online_changed())

        with self.canvas.before:
            Color(*theme.hex_rgba(theme.BG))
            self._bg = Rectangle(pos=self.pos, size=self.size)
            Color(*theme.hex_rgba(theme.AMBER, 0.05))
            self._glow = Ellipse(pos=(self.x - self.width * 0.4, self.y + self.height * 0.62),
                                 size=(self.width * 1.4, self.height * 0.8))
        self.bind(pos=self._paint, size=self._paint)

        self.main = BoxLayout(orientation="vertical", size_hint=(1, 1))
        self.add_widget(self.main)
        self.content = FloatLayout(size_hint=(1, 1))
        self.main.add_widget(self.content)
        self.nav = NavBar([("home", "home", "首页"), ("map", "map", "地图"),
                           ("mine", "user", "我的")], self.show)
        self.main.add_widget(self.nav)

        self.overlay = FloatLayout(size_hint=(1, 1))
        self.add_widget(self.overlay)
        self.toasts = ToastLayer()
        self.add_widget(self.toasts)

        self.location = provider_for(service.profile.location_mode, {})
        service.location = self.location
        self._location_mode = service.profile.location_mode
        service.on("profile", self._on_profile_event)
        self.show("home")

    # ------------------------------------------------------------ 背景
    def _paint(self, *_args):
        self._bg.pos = self.pos
        self._bg.size = self.size
        self._glow.pos = (self.x - self.width * 0.4, self.y + self.height * 0.62)
        self._glow.size = (self.width * 1.4, self.height * 0.8)

    # ------------------------------------------------------------ 启动
    def start(self) -> None:
        self.location.start(self._on_fix)
        self._provider_started = True
        if not getattr(self.location, "running", False):
            # 安卓权限被拒 / 没有定位服务时，退回模拟定位，保证地图和跑步仍可用
            from ..location import SimulatedWalker

            fallback = SimulatedWalker(self.service.current_center())
            fallback.start(self._on_fix)
            self.location = fallback
            self.service.location = fallback
        Clock.schedule_once(lambda _dt: self.flush_notices(), 0.5)
        Clock.schedule_once(lambda _dt: self._maybe_challenge(), 1.6)
        Clock.schedule_interval(self._heartbeat, 30.0)
        Clock.schedule_interval(self._flush_loop, 1.2)
        Clock.schedule_interval(self._online_poll, 6.0)
        Window.bind(on_keyboard=self._on_keyboard)
        # 上次连过服务器就自动重连；也可以用环境变量指定
        if self.service.profile.server_url and self.service.profile.token:
            Clock.schedule_once(lambda _dt: self._auto_connect(), 0.8)
        else:
            env_url = os.environ.get("DOGTRACKS_SERVER", "").strip()
            if env_url:
                Clock.schedule_once(lambda _dt: self._connect_server(env_url), 1.0)
            else:
                Clock.schedule_once(
                    lambda _dt: self.toasts.push(
                        "单机模式：到「我的 → 联机服务器」可连真人玩家", "info"), 2.2)

    def stop(self) -> None:
        try:
            self.location.stop()
        except Exception:
            pass
        self.service.save()

    def _on_fix(self, fix: dict) -> None:
        def apply(_dt):
            self.service.set_fix(fix["lat"], fix["lon"], fix.get("accuracy", 5.0),
                                 fix.get("source", "gnss"))
            if self.run_screen is not None:
                self.run_screen.on_fix(fix)
            elif self.current == "map" and "map" in self.screens:
                screen = self.screens["map"]
                screen.map.set_fix(fix)
                if not getattr(screen, "_fitted", True):
                    screen.refresh()

        Clock.schedule_once(apply, 0)

    def _heartbeat(self, _dt):
        self.service.refresh()
        self._maybe_challenge()
        self._refresh_visible()

    def _flush_loop(self, _dt):
        self.flush_notices()

    # ------------------------------------------------------------ 返回键
    def _on_keyboard(self, _window, key, *_args):
        if key not in (27, 1001):  # 桌面 Esc / 安卓返回
            return False
        if self.overlay.children:
            top = self.overlay.children[0]
            if isinstance(top, WaitingOverlay):
                self._cancel_online_duel()
            elif hasattr(top, "_confirm_close"):
                top._confirm_close()
            elif hasattr(top, "_action"):
                top._action()
            elif hasattr(top, "close"):
                top.close()
            return True
        if self.current != "home":
            self.show("home")
            return True
        return False

    def _maybe_challenge(self):
        before = self.service.incoming is not None
        challenge = self.service.maybe_challenge()
        if challenge and not before:
            self._refresh_visible()
            self.flush_notices()

    def flush_notices(self):
        for item in self.service.pop_notices():
            self.toasts.push(item["text"], item.get("kind", "info"))

    # ------------------------------------------------------------ 页面
    def show(self, name: str) -> None:
        if name not in self.screens:
            self.screens[name] = self._build_screen(name)
        screen = self.screens[name]
        self.content.clear_widgets()
        screen.pos_hint = {"x": 0, "y": 0}
        self.content.add_widget(screen)
        screen.opacity = 0
        Animation(opacity=1, d=0.16).start(screen)
        self.current = name
        self.nav.select(name, notify=False)
        # 提示条避开当前页底部的操作区
        self.toasts.bottom_offset = dp({"home": 152, "map": 244, "mine": 90}.get(name, 96))
        if hasattr(screen, "refresh"):
            screen.refresh()
        self.flush_notices()

    def _build_screen(self, name: str) -> Widget:
        if name == "home":
            return HomeScreen(self.service, on_duel=self._prompt_duel,
                              on_accept=self._accept_challenge,
                              on_decline=self._decline_challenge,
                              on_pick=self._pick_target,
                              on_map=lambda: self.show("map"))
        if name == "map":
            return MapScreen(self.service, on_run=self._open_run, on_pee=self._pee,
                             on_duel=self._prompt_duel)
        if name == "mine":
            return MineScreen(self.service, on_rename=self._rename_dialog,
                              on_reset=self._reset_dialog, on_about=self._about_dialog,
                              on_help=self._help_dialog, on_server=self._server_dialog)
        raise ValueError(name)

    def _refresh_visible(self):
        screen = self.screens.get(self.current)
        if screen is not None and hasattr(screen, "refresh"):
            screen.refresh()

    # ------------------------------------------------------------ 决斗
    def _pick_target(self):
        dogs = self.service.nearby_dogs()
        if not dogs:
            self.toasts.push("附近还没有别的狗", "info")
            return
        sheet = TargetSheet(dogs, theme.color_of, on_pick=self._start_duel)
        self.overlay.add_widget(sheet)
        sheet.open()

    def _prompt_duel(self, dog: NearbyDog):
        stats = self.service.stats()
        body = (f"对手　{dog.name}　Lv.{dog.level} · 犬龄 {dog.age_days} 天 · 尿意值 {dog.urine}\n"
                f"你　　{self.service.profile.name}　Lv.{stats['level']} · 犬龄 {stats['age_days']} 天 · "
                f"尿意值 {stats['urine']}\n\n"
                f"本次移动 {stats['movement_m']:.0f} m，决斗胜率 +{stats['movement_bonus']:.1f}%\n"
                "三回合分别比拼尿意值、犬龄、等级，胜率高者赢 1 枚硬币。")
        dlg = Dialog(f"向「{dog.name}」发起决斗？", body,
                     [("再想想", "ghost", None),
                      ("开打", "primary", lambda: self._start_duel(dog))])
        self.overlay.add_widget(dlg)
        dlg.open()

    def _start_duel(self, dog: NearbyDog):
        if self.service.is_online:
            self._start_online_duel(dog)
            return
        try:
            plan, record = self.service.duel_with(dog)
        except Exception as exc:
            self.toasts.push(f"决斗失败：{exc}", "error")
            return
        screen = DuelScreen(self.service, dog, plan, record, on_close=self._after_duel)
        self.overlay.add_widget(screen)
        screen.open()
        self._refresh_visible()

    def _after_duel(self):
        self.flush_notices()
        self._refresh_visible()
        if self.service.is_online:
            self.service.sync_online()

    def _accept_challenge(self):
        if self.service.is_online:
            self.service.respond_online(True, self._on_incoming_result)
            return
        result = self.service.respond_incoming(True)
        if result is None:
            self._refresh_visible()
            return
        plan, record = result
        challenge_dog = record
        dog = next((d for d in self.service.dogs if d.id == record.opponent_id), None)
        if dog is None:
            dog = NearbyDog(id=record.opponent_id, name=record.opponent_name, seed=record.opponent_seed,
                            color_id=record.opponent_color, lat=0, lon=0,
                            level=plan.their_level, age_days=plan.their_age,
                            urine=plan.their_urine, coins=0)
        self._refresh_visible()
        screen = DuelScreen(self.service, dog, plan, record, on_close=self._after_duel)
        self.overlay.add_widget(screen)
        screen.open()

    def _decline_challenge(self):
        if self.service.is_online:
            self.service.respond_online(False, self._on_decline_result)
            return
        self.service.respond_incoming(False)
        self.flush_notices()
        self._refresh_visible()

    # ------------------------------------------------------------ 真人联机
    def _auto_connect(self):
        if self.service.is_online:
            return
        self.service.connect_online(self.service.profile.server_url, self._on_connected)

    def _online_poll(self, _dt=None):
        if self.service.is_online:
            self.service.sync_online(self._on_online_sync)

    def _on_online_sync(self, ok: bool, _msg: str = ""):
        if ok:
            self._refresh_visible()
            self.flush_notices()

    def _on_online_changed(self):
        self._refresh_visible()

    def _server_dialog(self):
        profile = self.service.profile
        state = "已连接" if self.service.is_online else "单机（附近是模拟狗）"
        field = TextField(text=profile.server_url or "http://127.0.0.1:8765",
                          hint_text="http://服务器IP:8765")
        actions = [("取消", "ghost", None)]
        if self.service.is_online:
            actions.append(("断开连接", "danger", self._disconnect_server))
        else:
            actions.append(("连接", "primary", lambda: self._connect_server(field.text)))
        dlg = Dialog("联机服务器", f"当前状态：{state}\n连接后附近会显示真人玩家，"
                                   f"决斗邀请由对方在 App 里应战。",
                     actions, extra=[field])
        self.overlay.add_widget(dlg)
        dlg.open()

    def _connect_server(self, url: str):
        url = (url or "").strip()
        if not url:
            self.toasts.push("先填写服务器地址，例如 http://127.0.0.1:8765", "warn")
            return
        self.toasts.push("正在连接服务器…", "info")
        self.service.connect_online(url, self._on_connected)

    def _on_connected(self, ok: bool, message: str):
        if ok:
            self.toasts.push("联机已开启，附近都是真人玩家", "success")
            self.service.sync_online(self._on_online_sync)
        else:
            self.toasts.push(f"连接失败：{message}", "error")
        mine = self.screens.get("mine")
        if mine is not None:
            mine.refresh()

    def _disconnect_server(self):
        self.service.disconnect_online()
        self.toasts.push("已断开服务器，回到单机模式", "info")
        mine = self.screens.get("mine")
        if mine is not None:
            mine.refresh()

    # ------------------------------------------------------------ 真人决斗
    def _start_online_duel(self, dog: NearbyDog):
        self.toasts.push(f"正在向「{dog.name}」发送决斗邀请…", "info")

        def sent(ok: bool, duel):
            if not ok:
                self.toasts.push(f"发送失败：{duel}", "error")
                return
            self._waiting_duel_id = duel.get("duel_id")
            overlay = WaitingOverlay(dog.name, on_cancel=self._cancel_online_duel)
            self._waiting_overlay = overlay
            self.overlay.add_widget(overlay)
            overlay.open()
            self._waiting_event = Clock.schedule_interval(self._poll_waiting, 1.5)

        self.service.challenge_online(dog, sent)

    def _poll_waiting(self, _dt=None):
        if not self._waiting_duel_id or self._waiting_overlay is None:
            return
        self.service.poll_duel_online(self._waiting_duel_id, self._on_waiting_status)

    def _on_waiting_status(self, ok: bool, duel):
        if not ok:
            return
        status = duel.get("status")
        if status == "accepted":
            self._stop_waiting()
            self.toasts.push("对方应战了！", "challenge")
            self._show_online_duel(duel.get("result") or {})
        elif status in ("declined", "expired", "cancelled"):
            self._stop_waiting()
            text = {"declined": "对方拒绝了决斗", "expired": "决斗邀请过期了",
                    "cancelled": "决斗已取消"}.get(status, "决斗结束")
            self.toasts.push(text, "warn")
            self._refresh_visible()

    def _cancel_online_duel(self):
        duel_id = self._waiting_duel_id
        self._stop_waiting()
        if duel_id:
            self.service.cancel_duel_online(duel_id)
        self.toasts.push("已取消决斗邀请", "info")

    def _stop_waiting(self):
        if self._waiting_event is not None:
            Clock.unschedule(self._waiting_event)
            self._waiting_event = None
        if self._waiting_overlay is not None:
            self._waiting_overlay.close()
            self._waiting_overlay = None
        self._waiting_duel_id = None

    def _on_incoming_result(self, ok: bool, duel):
        if not ok:
            self.toasts.push(f"应战失败：{duel}", "error")
            return
        if duel.get("status") != "accepted":
            self.toasts.push("这场决斗已经失效", "warn")
            self._refresh_visible()
            return
        self._refresh_visible()
        self._show_online_duel(duel.get("result") or {})

    def _on_decline_result(self, ok: bool, _duel=None):
        if ok:
            self.toasts.push("你选择了忍让，但你的狗在龇牙", "info")
        self._refresh_visible()

    def _show_online_duel(self, payload: dict):
        if not payload:
            self.toasts.push("决斗结果缺失", "error")
            return
        plan = plan_from_payload(payload)
        info = payload.get("opponent") or {}
        dog = dog_from_opponent(info, plan)
        record = record_from_payload(payload, plan, dog)
        if plan.winner == "me":
            self.toasts.push("赢了！+1 枚硬币", "success")
        screen = DuelScreen(self.service, dog, plan, record, on_close=self._after_duel)
        self.overlay.add_widget(screen)
        screen.open()
        self.service.sync_online()

    # ------------------------------------------------------------ 撒尿 / 跑步
    def _pee(self):
        if self.service.is_online:
            fix = self.service.fix
            if fix is None:
                self.toasts.push("还没有定位，等 GPS 一下", "warn")
                return
            self.toasts.push("正在让服务器确认这块地…", "info")
            self.service.pee_online(float(fix["lat"]), float(fix["lon"]), self._on_pee_result)
            return
        try:
            territory = self.service.pee()
        except Exception as exc:
            self.toasts.push(str(exc), "warn")
            return
        self.toasts.push(f"标记成功：{territory.area_m2:.0f} ㎡ 归你了", "success")
        self.flush_notices()
        self._refresh_visible()

    def _on_pee_result(self, ok: bool, data):
        if ok:
            area = float((data or {}).get("area_m2", 0.0))
            self.toasts.push(f"标记成功：{area:.0f} ㎡ 归你了", "success")
        else:
            self.toasts.push(str(data), "warn")
        self._refresh_visible()

    def _open_run(self):
        screen = RunScreen(self.service, on_close=self._close_run, on_saved=self._run_saved)
        self.run_screen = screen
        self.overlay.add_widget(screen)
        screen.open()

    def _close_run(self):
        if self.run_screen is not None and self.run_screen.parent:
            self.overlay.remove_widget(self.run_screen)
        self.run_screen = None
        self.flush_notices()
        self._refresh_visible()

    def _run_saved(self):
        self.flush_notices()
        self._refresh_visible()

    # ------------------------------------------------------------ 设置弹窗
    def _dialog(self, title: str, body: str = "",
                actions=()) -> Dialog:
        dlg = Dialog(title, body, actions)
        self.overlay.add_widget(dlg)
        dlg.open()
        return dlg

    def _rename_dialog(self):
        holder = {}

        def save():
            try:
                self.service.rename(holder["field"].text)
            except GameError as exc:
                self.toasts.push(str(exc), "warn")
                return
            holder["dlg"].close()
            self._refresh_visible()

        field = TextField(text=self.service.profile.name, hint_text="最多 12 个字")
        dlg = Dialog("给狗狗起个名字", "",
                     [("取消", "ghost", None), ("保存", "primary", save)],
                     extra=[field])
        holder["field"] = field
        holder["dlg"] = dlg
        self.overlay.add_widget(dlg)
        dlg.open()
        field.focus = True

    def _reset_dialog(self):
        def do_reset():
            self.service.reset()
            self._provider_restart()
            self.toasts.push("存档已清空，重新做一只小狗吧", "info")
            self._refresh_visible()

        self._dialog("清空所有数据？",
                     "领地、尿意值、硬币和决斗记录都会被删除，且无法恢复。",
                     [("取消", "ghost", None), ("确认清空", "danger", do_reset)])

    def _about_dialog(self):
        body = (
            "小狗撒尿 DogTracks v{ver}-{tag}\n\n"
            "纯 Python 编写的狗狗圈地社交 App，UI 使用 Kivy。\n\n"
            "依赖库：\n"
            "· Kivy 2.3.1（MIT）\n"
            "· SDL2（zlib）\n"
            "· Noto Sans SC 字体（SIL OFL 1.1）\n"
            "· 可选：requests（Apache-2.0）、pyjnius（Apache-2.0）\n\n"
            "完整协议与开源地址见项目 docs/依赖与开源协议.md。"
        ).format(ver=config.VERSION, tag=config.BUILD_TAG)
        self._dialog("关于小狗撒尿", body, [("知道了", "primary", None)])

    def _help_dialog(self):
        body = (
            "圈地：点「开始跑步」，绕一圈回到起点（误差 10m 内）即闭合，圈住的面积算你的领地。\n\n"
            "撒尿：每 7 天（周日 00:00 结算）获得 10 点尿意值，生成 7 天后过期；"
            "每次撒尿消耗 1 点，在地图上留下一个尿点。\n\n"
            "决斗：三回合分别比尿意值（+20%）、犬龄（+30%）、等级（+30%），"
            "打开软件后每移动 1 米胜率再 +0.1%；胜率高者赢 1 枚硬币。"
            "胜率超过 100% 时，每多 10% 末尾多一个大感叹号（只影响显示）。\n\n"
            "等级 = 领地数 ÷ 10，向上取整。\n\n"
            "颜色：领地有六种颜色，可在「我的」里更换；被挑战时会出现在首页顶部。"
        )
        self._dialog("怎么玩", body, [("开始遛狗", "primary", None)])

    # ------------------------------------------------------------ 定位源
    def _on_profile_event(self, *_args):
        mode = self.service.profile.location_mode
        if mode != self._location_mode:
            self._location_mode = mode
            self._provider_restart()

    def _provider_restart(self):
        try:
            self.location.stop()
        except Exception:
            pass
        self.location = provider_for(self.service.profile.location_mode, {})
        self.service.location = self.location
        if self._provider_started:
            self.location.start(self._on_fix)
            if not getattr(self.location, "running", False):
                from ..location import SimulatedWalker

                fallback = SimulatedWalker(self.service.current_center())
                fallback.start(self._on_fix)
                self.location = fallback
                self.service.location = fallback


class DogTracksApp:
    """把 App 组装起来（真正的 App 实例在 run.py 里创建）。"""

    @staticmethod
    def root_for(service: GameService) -> Root:
        return Root(service)
