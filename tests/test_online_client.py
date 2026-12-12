"""联机客户端端到端测试：真实 HTTP 服务器 + 两个 GameService 实例。

python -m unittest tests.test_online_client -v
"""

from __future__ import annotations

import tempfile
import threading
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dogtracks.geometry import destination
from dogtracks.service import GameService
from dogtracks.storage import Store
from server.app import make_server


class OnlineClientTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.httpd = make_server("127.0.0.1", 0,
                                 str(Path(self.tmp.name) / "server.db"))
        self.port = self.httpd.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

        self.a = self._service("A")
        self.b = self._service("B")
        self.assertTrue(self._connect(self.a, "阿A", "red"))
        self.assertTrue(self._connect(self.b, "阿B", "blue"))

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.httpd.store.close()
        self.tmp.cleanup()

    # ------------------------------------------------------------ helpers
    def _service(self, tag: str) -> GameService:
        store = Store(Path(self.tmp.name) / f"{tag}.json")
        service = GameService(store)
        service.set_dispatcher(lambda fn: fn())  # 测试里直接执行，不经过 Kivy
        return service

    def _wait(self, fn, timeout: float = 6.0):
        event = threading.Event()
        result = {}

        def done(ok, payload):
            result["ok"] = ok
            result["payload"] = payload
            event.set()

        fn(done)
        self.assertTrue(event.wait(timeout), "等待回调超时")
        return result["ok"], result["payload"]

    def _connect(self, service: GameService, name: str, color: str) -> bool:
        service.profile.name = name
        service.profile.color_id = color
        ok, _ = self._wait(lambda cb: service.connect_online(self.url, cb))
        return ok

    def _sync(self, service: GameService):
        return self._wait(lambda cb: service.sync_online(cb))

    def _place(self, service: GameService, lat: float, lon: float):
        """设置位置，并同步确认服务器已收到（避免后台推送的竞态）。"""
        service.set_fix(lat, lon, accuracy=3.0)
        data = service.online_client.fix(lat, lon, 3.0)
        service._replace_from_sync(data["sync"])

    def _loop(self, center, radius=40.0):
        pts = [destination(center, i * 30.0, radius) for i in range(12)]
        pts.append(pts[0])
        return pts

    # ------------------------------------------------------------ tests
    def test_connect_and_identity(self):
        self.assertTrue(self.a.is_online)
        self.assertTrue(self.a.profile.token)
        self.assertEqual(self.a.profile.server_url, self.url)
        ok, _ = self._sync(self.a)
        self.assertTrue(ok)
        self.assertEqual(self.a.my_urine(), 10)

    def test_nearby_real_player(self):
        self._place(self.a, 30.0, 120.0)
        self._place(self.b, 30.0, 120.001)
        ok, _ = self._sync(self.a)
        self.assertTrue(ok)
        ids = [dog.id for dog in self.a.dogs]
        self.assertIn(self.b.profile.id, ids)
        dog = next(d for d in self.a.dogs if d.id == self.b.profile.id)
        self.assertAlmostEqual(dog.distance_m, 96.0, delta=6.0)
        self.assertEqual(dog.name, "阿B")

    def test_push_loop(self):
        self.a.set_fix(30.0, 120.0, accuracy=3.0)
        ok, territory = self._wait(
            lambda cb: self.a.push_loop_online(self._loop((30.0, 120.0)), cb))
        self.assertTrue(ok, territory)
        self.assertGreater(territory["area_m2"], 1000.0)
        self.assertEqual(self.a.my_tiles, 1)
        self.assertGreaterEqual(self.a.my_level, 1)

    def test_online_duel(self):
        self._place(self.a, 30.0, 120.0)
        self._place(self.b, 30.0, 120.001)
        self._sync(self.a)
        target = next(d for d in self.a.dogs if d.id == self.b.profile.id)

        ok, duel = self._wait(lambda cb: self.a.challenge_online(target, cb))
        self.assertTrue(ok, duel)
        duel_id = duel["duel_id"]

        ok, _ = self._sync(self.b)
        self.assertTrue(ok)
        self.assertIsNotNone(self.b.incoming)
        self.assertEqual(self.b.incoming.id, duel_id)

        ok, result = self._wait(lambda cb: self.b.respond_online(True, cb))
        self.assertTrue(ok, result)
        self.assertEqual(result["status"], "accepted")
        plan_payload = result["result"]
        self.assertIn(plan_payload["winner"], ("me", "them"))
        self.assertEqual(len(plan_payload["rounds"]), 3)

        # 挑战者轮询拿到结果
        ok, status = self._wait(lambda cb: self.a.poll_duel_online(duel_id, cb))
        self.assertTrue(ok)
        self.assertEqual(status["status"], "accepted")
        self.assertIn("result", status)

        # 硬币只加 1
        self._sync(self.a)
        self._sync(self.b)
        self.assertEqual(self.a.profile.coins + self.b.profile.coins, 1)

    def test_cancel_duel(self):
        self._place(self.a, 30.0, 120.0)
        self._place(self.b, 30.0, 120.001)
        self._sync(self.a)
        target = next(d for d in self.a.dogs if d.id == self.b.profile.id)
        ok, duel = self._wait(lambda cb: self.a.challenge_online(target, cb))
        self.assertTrue(ok, duel)
        ok, _ = self._wait(lambda cb: self.a.cancel_duel_online(duel["duel_id"], cb))
        self.assertTrue(ok)
        self._sync(self.b)
        self.assertIsNone(self.b.incoming)

    def test_pee_online(self):
        self.a.set_fix(30.0, 120.0, accuracy=3.0)
        before = self.a.my_urine()
        ok, territory = self._wait(
            lambda cb: self.a.pee_online(30.0, 120.0, cb))
        self.assertTrue(ok, territory)
        self.assertEqual(self.a.my_urine(), before - 1)
        self.assertEqual(territory["kind"], "pee")


if __name__ == "__main__":
    unittest.main(verbosity=2)
