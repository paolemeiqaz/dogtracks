"""开发工具：启动本地服务器 + 真人联机演示，并截图。

    python tools/online_demo.py

会启动一个内存/临时 SQLite 服务器，注册 3 个"真人"账号，把 App 连上去，
演示附近的人、被挑战、应战、发起决斗与等待对方应战。
"""

import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path

os.environ.setdefault("KIVY_NO_ARGS", "1")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

SHOTS = os.path.join(ROOT, "shots")
TMP = tempfile.mkdtemp(prefix="dogtracks-online-")
os.environ["DOGTRACKS_DATA"] = TMP

from kivy.config import Config

Config.set("graphics", "width", "412")
Config.set("graphics", "height", "892")
Config.set("graphics", "resizable", "0")
Config.set("graphics", "multisamples", "0")

from kivy.clock import Clock

from dogtracks.geometry import destination
from dogtracks.service import GameService
from dogtracks.ui.mainapp import DogTracksApp
from server.app import make_server
from tools.capture import capture


def shot(name):
    return capture(name, SHOTS)


class Api:
    def __init__(self, base):
        self.base = base
        self.token = ""

    def call(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as exc:
            return json.loads(exc.read().decode())

    def register(self, name, color):
        data = self.call("POST", "/api/register", {"name": name, "color": color})
        self.token = data["token"]
        return data["user_id"], data["sync"]

    def fix(self, lat, lon):
        return self.call("POST", "/api/fix", {"lat": lat, "lon": lon, "accuracy": 2.5})

    def challenge(self, target_id):
        return self.call("POST", "/api/duel/challenge", {"target_id": target_id})

    def respond(self, duel_id, accept=True):
        return self.call("POST", "/api/duel/respond",
                         {"duel_id": duel_id, "accept": accept})


class OnlineDemoApp(DogTracksApp):
    def build(self):
        self.httpd = make_server("127.0.0.1", 0, os.path.join(TMP, "server.db"))
        self.port = self.httpd.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

        self.npcs = {}
        self.api = {}
        for name, color, distance, bearing in (
            ("年糕", "blue", 120.0, 20.0),
            ("三花", "yellow", 240.0, 130.0),
            ("雪球", "green", 380.0, 250.0),
        ):
            api = Api(self.url)
            pos = destination((40.0169, 116.3906), bearing, distance)
            user_id, _ = api.register(name, color)
            api.fix(pos[0], pos[1])
            self.npcs[name] = (api, user_id, pos)

        self.service = GameService()
        self.service.profile.name = "小汪"
        self.service.profile.color_id = "red"
        self.service_override = self.service
        root = super().build()
        return root

    def on_start(self):
        super().on_start()
        self.steps = [
            (2.0, self.show_mine_offline),
            (0.6, lambda: shot("20_mine_offline")),
            (0.4, self.connect),
            (2.4, self.show_mine_connected),
            (0.6, self.scroll_mine_bottom),
            (0.6, lambda: shot("21_mine_online")),
            (0.6, self.show_home_online),
            (0.8, lambda: shot("22_home_online")),
            (0.6, self.make_incoming),
            (1.6, lambda: shot("23_home_challenge")),
            (0.4, self.accept_incoming),
            (1.2, lambda: shot("24_duel_incoming")),
            (4.6, lambda: shot("25_duel_incoming_result")),
            (0.6, self.close_overlay),
            (0.8, self.start_outgoing),
            (1.0, lambda: shot("26_waiting")),
            (0.6, self.accept_outgoing),
            (2.2, lambda: shot("27_duel_outgoing")),
            (4.0, lambda: shot("28_duel_outgoing_result")),
            (0.6, self.close_overlay),
            (0.8, self.show_home_final),
            (0.8, lambda: shot("29_home_final_online")),
        ]
        Clock.schedule_once(self._next, 1.0)

    # ------------------------------------------------------------ 步骤
    def _next(self, _dt=None):
        if not self.steps:
            Clock.schedule_once(lambda _dt: self.stop(), 1.2)
            return
        delay, fn = self.steps.pop(0)
        Clock.schedule_once(lambda _dt: self._step(fn), delay)

    def _step(self, fn):
        try:
            fn()
        except Exception:
            import traceback

            traceback.print_exc()
        self._next()

    def show_mine_offline(self):
        self.root_widget.show("mine")

    def connect(self):
        self.root_widget._connect_server(self.url)

    def show_home_online(self):
        print("ONLINE", self.service.is_online, "DOGS", [d.name for d in self.service.dogs])
        self.root_widget.show("home")

    def show_mine_connected(self):
        self.root_widget.show("mine")

    def scroll_mine_bottom(self):
        mine = self.root_widget.screens["mine"]
        mine.children[0].scroll_y = 0

    def make_incoming(self):
        api, user_id, _ = self.npcs["年糕"]
        resp = api.challenge(self.service.profile.id)
        print("CHALLENGE", resp)
        data = self.service.online_client.sync()
        self.service._replace_from_sync(data["sync"])
        self.root_widget.screens["home"].refresh()

    def accept_incoming(self):
        print("INCOMING", self.service.incoming.dog.name if self.service.incoming else None)
        self.root_widget._accept_challenge()

    def start_outgoing(self):
        dog = next(d for d in self.service.dogs if d.name == "三花")
        self.root_widget._start_duel(dog)

    def accept_outgoing(self):
        duel_id = self.root_widget._waiting_duel_id
        print("OUTGOING DUEL", duel_id)
        api, user_id, _ = self.npcs["三花"]
        print("ACCEPT", api.respond(duel_id, True).get("duel", {}).get("status"))

    def close_overlay(self):
        for child in list(self.root_widget.overlay.children):
            if hasattr(child, "_action"):
                child._action()
            elif hasattr(child, "close"):
                child.close()

    def show_home_final(self):
        self.root_widget.show("home")

    def stop(self):
        try:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd.store.close()
        except Exception:
            pass
        from kivy.app import App

        App.stop(self)


OnlineDemoApp().run()
