"""联机服务器测试：python -m unittest tests.test_server -v"""

from __future__ import annotations

import json
import math
import tempfile
import threading
import time
import unittest
from pathlib import Path
import sys
import urllib.error
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dogtracks import config
from dogtracks.geometry import destination
from server.app import make_server


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.httpd = make_server("127.0.0.1", 0, str(Path(self.tmp.name) / "server.db"))
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.port}"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.httpd.store.close()
        self.tmp.cleanup()

    # ------------------------------------------------------------ helpers
    def call(self, method, path, body=None, token=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def register(self, name, color="red"):
        status, data = self.call("POST", "/api/register", {"name": name, "color": color})
        self.assertEqual(status, 200, data)
        return data["token"], data["user_id"]

    def fix(self, token, lat, lon):
        status, data = self.call("POST", "/api/fix",
                                 {"lat": lat, "lon": lon, "accuracy": 3.0}, token)
        self.assertEqual(status, 200, data)
        return data["sync"]

    def loop_points(self, center, radius=40.0):
        pts = [destination(center, i * 30.0, radius) for i in range(12)]
        pts.append(pts[0])
        return pts

    # ------------------------------------------------------------ tests
    def test_health(self):
        status, data = self.call("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])

    def test_register_and_auth(self):
        token, user_id = self.register("小汪")
        status, data = self.call("GET", "/api/sync", token=token)
        self.assertEqual(status, 200, data)
        self.assertEqual(data["sync"]["user"]["id"], user_id)
        self.assertEqual(data["sync"]["user"]["urine"], config.WEEKLY_URINE)
        status, _ = self.call("GET", "/api/sync")
        self.assertEqual(status, 401)
        status, _ = self.call("GET", "/api/sync", token="bad-token")
        self.assertEqual(status, 401)

    def test_nearby_and_position(self):
        token_a, id_a = self.register("阿A", "blue")
        token_b, id_b = self.register("阿B", "green")
        self.fix(token_a, 30.0, 120.0)
        self.fix(token_b, 30.0, 120.001)  # 约 96m
        status, data = self.call("GET", "/api/sync", token=token_a)
        self.assertEqual(status, 200)
        nearby = data["sync"]["nearby"]
        self.assertEqual(len(nearby), 1, nearby)
        self.assertEqual(nearby[0]["id"], id_b)
        self.assertAlmostEqual(nearby[0]["distance_m"], 96.0, delta=3.0)
        self.assertGreaterEqual(nearby[0]["level"], 1)

    def test_territory_validation(self):
        token, _ = self.register("圈地汪")
        self.fix(token, 30.0, 120.0)
        points = self.loop_points((30.0, 120.0))
        status, data = self.call("POST", "/api/territory",
                                 {"kind": "loop", "points": points}, token)
        self.assertEqual(status, 200, data)
        self.assertGreater(data["territory"]["area_m2"], 1000.0)
        self.assertEqual(data["sync"]["user"]["tiles"], 1)

        # 没闭合
        open_points = [destination((30.0, 120.0), 90.0, i * 15.0) for i in range(6)]
        status, data = self.call("POST", "/api/territory",
                                 {"kind": "loop", "points": open_points}, token)
        self.assertEqual(status, 400, data)
        self.assertIn("error", data)

    def test_pee_consumes_urine(self):
        token, _ = self.register("撒尿汪")
        self.fix(token, 30.0, 120.0)
        status, data = self.call("POST", "/api/pee", {"lat": 30.0, "lon": 120.0}, token)
        self.assertEqual(status, 200, data)
        self.assertEqual(data["sync"]["user"]["urine"], config.WEEKLY_URINE - 1)
        self.assertEqual(data["territory"]["kind"], "pee")
        for _ in range(config.WEEKLY_URINE - 1):
            status, data = self.call("POST", "/api/pee", {"lat": 30.0, "lon": 120.0}, token)
            self.assertEqual(status, 200)
        status, data = self.call("POST", "/api/pee", {"lat": 30.0, "lon": 120.0}, token)
        self.assertEqual(status, 409)

    def test_duel_accept_and_coin(self):
        token_a, id_a = self.register("挑战者", "red")
        token_b, id_b = self.register("应战者", "blue")
        self.fix(token_a, 30.0, 120.0)
        self.fix(token_b, 30.0, 120.001)
        # 给挑战者一些优势：圈地提升等级
        self.call("POST", "/api/territory",
                  {"kind": "loop", "points": self.loop_points((30.0, 120.0))}, token_a)

        status, data = self.call("POST", "/api/duel/challenge", {"target_id": id_b}, token_a)
        self.assertEqual(status, 200, data)
        duel_id = data["duel"]["duel_id"]

        # 对方能看到被挑战
        status, data_b = self.call("GET", "/api/sync", token=token_b)
        incoming = data_b["sync"]["incoming"]
        self.assertEqual(len(incoming), 1)
        self.assertEqual(incoming[0]["duel_id"], duel_id)
        self.assertEqual(incoming[0]["from"]["id"], id_a)

        status, resp = self.call("POST", "/api/duel/respond",
                                 {"duel_id": duel_id, "accept": True}, token_b)
        self.assertEqual(status, 200, resp)
        self.assertEqual(resp["duel"]["status"], "accepted")
        result = resp["duel"]["result"]
        self.assertIn(result["winner"], ("me", "them"))
        self.assertEqual(len(result["rounds"]), 3)
        self.assertIn("my_rate", result)
        # 胜者硬币 +1
        coins_a = resp["sync"]["user"]["coins"]  # B 视角
        status, data_a = self.call("GET", "/api/sync", token=token_a)
        total_coins = data_a["sync"]["user"]["coins"] + coins_a
        self.assertEqual(total_coins, 1)

        # 状态接口对挑战者可见
        status, status_data = self.call("GET", f"/api/duel/{duel_id}", token=token_a)
        self.assertEqual(status, 200)
        self.assertEqual(status_data["duel"]["status"], "accepted")
        self.assertIn("result", status_data["duel"])

    def test_duel_decline(self):
        token_a, id_a = self.register("甲")
        token_b, id_b = self.register("乙")
        self.fix(token_a, 30.0, 120.0)
        self.fix(token_b, 30.0, 120.001)
        status, data = self.call("POST", "/api/duel/challenge", {"target_id": id_b}, token_a)
        duel_id = data["duel"]["duel_id"]
        status, resp = self.call("POST", "/api/duel/respond",
                                 {"duel_id": duel_id, "accept": False}, token_b)
        self.assertEqual(status, 200)
        self.assertEqual(resp["duel"]["status"], "declined")
        status, status_data = self.call("GET", f"/api/duel/{duel_id}", token=token_a)
        self.assertEqual(status_data["duel"]["status"], "declined")

    def test_movement_bonus_applied(self):
        token_a, id_a = self.register("跑者", "red")
        token_b, id_b = self.register("路人", "blue")
        # 打开 App 后走了约 300 米
        self.call("POST", "/api/session/start", {}, token_a)
        origin = (30.0, 120.0)
        self.fix(token_a, *origin)
        for step in (0.001, 0.002, 0.003):
            self.fix(token_a, 30.0 + step, 120.0)  # 每步约 111m，<500m
        status, data = self.call("GET", "/api/sync", token=token_a)
        movement = data["sync"]["user"]["movement"]
        self.assertGreater(movement, 250.0)

        self.fix(token_b, 30.0, 120.001)
        status, challenge = self.call("POST", "/api/duel/challenge", {"target_id": id_b}, token_a)
        duel_id = challenge["duel"]["duel_id"]
        status, resp = self.call("POST", "/api/duel/respond",
                                 {"duel_id": duel_id, "accept": True}, token_b)
        self.assertEqual(status, 200, resp)
        result = resp["duel"]["result"]
        # 接受方（B）视角：自己的加成为 0，对手的加成在 their_bonus_rate 里
        self.assertEqual(result["bonus_rate"], 0.0)
        self.assertGreater(result["their_bonus_rate"], 20.0)
        self.assertGreater(result["their_movement_m"], 250.0)
        # 挑战者视角也要能看到自己的加成
        status, status_data = self.call("GET", f"/api/duel/{duel_id}", token=token_a)
        view = status_data["duel"]["result"]
        self.assertGreater(view["bonus_rate"], 20.0)
        self.assertGreater(view["movement_m"], 250.0)

    def test_challenge_rules(self):
        token_a, id_a = self.register("独行侠")
        token_b, id_b = self.register("对手")
        status, data = self.call("POST", "/api/duel/challenge", {"target_id": id_a}, token_a)
        self.assertEqual(status, 400, data)
        status, data = self.call("POST", "/api/duel/challenge", {"target_id": id_b}, token_a)
        self.assertEqual(status, 200)
        duel_id = data["duel"]["duel_id"]
        # 同时只能有一场待处理决斗
        status, data = self.call("POST", "/api/duel/challenge", {"target_id": id_b}, token_a)
        self.assertEqual(status, 409, data)
        # 不是被挑战者不能应战
        status, data = self.call("POST", "/api/duel/respond",
                                 {"duel_id": duel_id, "accept": True}, token_a)
        self.assertEqual(status, 403, data)

    def test_update_profile(self):
        token, user_id = self.register("旧名字", "red")
        status, data = self.call("PUT", "/api/me", {"name": "新名字", "color": "purple"}, token)
        self.assertEqual(status, 200, data)
        self.assertEqual(data["sync"]["user"]["name"], "新名字")
        self.assertEqual(data["sync"]["user"]["color_id"], "purple")
        # 重连后仍能认出来
        status, data = self.call("GET", "/api/sync", token=token)
        self.assertEqual(data["sync"]["user"]["name"], "新名字")


if __name__ == "__main__":
    unittest.main(verbosity=2)
