"""核心规则单元测试：python -m unittest discover -s tests -t . -v"""

from __future__ import annotations

import json
import math
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dogtracks import config, social
from dogtracks.duel import exclamation_marks, make_plan, rate_text
from dogtracks.economy import (
    InsufficientUrine,
    UrineLedger,
    next_week_start,
    week_start_ts,
)
from dogtracks.geometry import (
    circle_polygon,
    destination,
    fmt_area,
    haversine_m,
    loop_close_error,
    path_length_m,
    point_in_polygon,
    polygon_area_m2,
    simplify_path,
)
from dogtracks.models import (
    COLOR_IDS,
    NearbyDog,
    Profile,
    Territory,
    UrineLot,
    level_from_tiles,
    level_progress,
)
from dogtracks.service import GameService
from dogtracks.storage import Store
from dogtracks.tracking import RunSession


def ts(*args) -> float:
    return datetime(*args).timestamp()


class GeometryTest(unittest.TestCase):
    def test_haversine_one_degree_lat(self):
        d = haversine_m((39.9, 116.4), (40.9, 116.4))
        self.assertAlmostEqual(d / 1000.0, 111.19, delta=1.0)

    def test_destination_roundtrip(self):
        origin = (31.2187, 121.5503)
        p = destination(origin, 45.0, 100.0)
        self.assertAlmostEqual(haversine_m(origin, p), 100.0, delta=0.5)

    def test_polygon_area_square(self):
        # 边长约 100m 的正方形
        a = (30.0, 120.0)
        b = destination(a, 90.0, 100.0)
        c = destination(b, 0.0, 100.0)
        d = destination(c, 270.0, 100.0)
        area = polygon_area_m2([a, b, c, d])
        self.assertAlmostEqual(area, 10000.0, delta=150.0)

    def test_point_in_polygon(self):
        poly = circle_polygon((30.0, 120.0), 50.0)
        self.assertTrue(point_in_polygon((30.0, 120.0), poly))
        self.assertFalse(point_in_polygon((30.001, 120.0), poly))

    def test_simplify_keeps_shape(self):
        pts = [(30.0 + i * 0.0001, 120.0) for i in range(30)]
        pts += [(30.0029, 120.0 + i * 0.0001) for i in range(30)]
        out = simplify_path(pts, 2.0)
        self.assertLess(len(out), len(pts))
        self.assertEqual(out[0], pts[0])
        self.assertEqual(out[-1], pts[-1])

    def test_loop_close_error(self):
        pts = [(30.0, 120.0), (30.0001, 120.0)]
        self.assertGreater(loop_close_error(pts), 10.0)
        pts = [(30.0, 120.0), (30.0001, 120.0), (30.0, 120.000001)]
        self.assertLess(loop_close_error(pts), 1.0)

    def test_format(self):
        self.assertEqual(fmt_area(999.0), "999 ㎡")


class UrineLedgerTest(unittest.TestCase):
    def setUp(self):
        # 2026-12-09 是周三
        self.wed = ts(2026, 12, 9, 20, 0, 0)
        self.sunday = ts(2026, 12, 13, 0, 0, 0)
        self.ledger = UrineLedger()

    def test_week_start_is_sunday_midnight(self):
        start = week_start_ts(self.wed)
        dt = datetime.fromtimestamp(start)
        self.assertEqual(dt.weekday(), 6)
        self.assertEqual((dt.hour, dt.minute, dt.second), (0, 0, 0))
        self.assertEqual(start, ts(2026, 12, 6, 0, 0, 0))

    def test_weekly_ten_points(self):
        granted, expired = self.ledger.settle(self.wed, self.wed)
        self.assertEqual(granted, 10)
        self.assertEqual(expired, 0)
        self.assertEqual(self.ledger.total(self.wed), 10)
        self.assertEqual(len(self.ledger.lots), 1)
        self.assertAlmostEqual(self.ledger.lots[0].expires_at, self.sunday)

    def test_no_double_grant(self):
        self.ledger.settle(self.wed, self.wed)
        self.ledger.settle(self.wed + 60, self.wed)
        self.assertEqual(self.ledger.total(self.wed + 60), 10)
        self.assertEqual(len(self.ledger.lots), 1)

    def test_consume_and_expiry(self):
        self.ledger.settle(self.wed, self.wed)
        self.ledger.consume(3, self.wed)
        self.assertEqual(self.ledger.total(self.wed), 7)
        # 周日 00:00 到点：旧批次整批删除，新批次发放
        now = self.sunday + 1
        granted, expired = self.ledger.settle(now, self.wed)
        self.assertEqual(expired, 7)
        self.assertEqual(granted, 10)
        self.assertEqual(self.ledger.total(now), 10)
        self.assertEqual(len(self.ledger.lots), 1)

    def test_bonus_lot_survives_weekly_expiry(self):
        self.ledger.settle(self.wed, self.wed)
        self.ledger.add_bonus(5, self.wed + 10, ttl_days=10)
        self.assertEqual(self.ledger.total(self.wed + 10), 15)
        now = self.sunday + 1
        self.ledger.settle(now, self.wed)
        # 只删到期的那一批，奖励批次必须留着
        self.assertEqual(self.ledger.total(now), 15)
        sources = sorted(lot.source for lot in self.ledger.lots)
        self.assertEqual(sources, ["bonus", "weekly"])

    def test_expired_bonus_deleted_too(self):
        self.ledger.settle(self.wed, self.wed)
        self.ledger.add_bonus(4, self.wed + 10, ttl_days=1)
        now = self.wed + 10 + 86400 + 5
        self.ledger.settle(now, self.wed)
        bonus = [l for l in self.ledger.lots if l.source == "bonus"]
        self.assertEqual(bonus, [])

    def test_consume_fifo(self):
        self.ledger.settle(self.wed, self.wed)
        early = self.ledger.add_bonus(2, self.wed + 10, ttl_days=2)
        taken = self.ledger.consume(1, self.wed + 20)
        self.assertEqual(taken[0][0].id, early.id)

    def test_insufficient(self):
        self.ledger.settle(self.wed, self.wed)
        with self.assertRaises(InsufficientUrine):
            self.ledger.consume(11, self.wed)

    def test_consume_cannot_be_refilled_by_settle(self):
        self.ledger.settle(self.wed, self.wed)
        for _ in range(10):
            self.ledger.consume(1, self.wed)
        self.assertEqual(self.ledger.total(self.wed), 0)
        self.ledger.settle(self.wed + 120, self.wed)
        self.assertEqual(self.ledger.total(self.wed + 120), 0)

    def test_weekly_usage(self):
        self.ledger.settle(self.wed, self.wed)
        self.ledger.consume(4, self.wed)
        left, total, expires = self.ledger.weekly_usage(self.wed)
        self.assertEqual((left, total), (6, 10))
        self.assertAlmostEqual(expires, self.sunday)

    def test_next_week_start(self):
        self.assertEqual(next_week_start(self.wed), self.sunday)


class LevelTest(unittest.TestCase):
    def test_level_ceil(self):
        self.assertEqual(level_from_tiles(0), 1)
        self.assertEqual(level_from_tiles(1), 1)
        self.assertEqual(level_from_tiles(10), 1)
        self.assertEqual(level_from_tiles(11), 2)
        self.assertEqual(level_from_tiles(20), 2)
        self.assertEqual(level_from_tiles(21), 3)
        self.assertEqual(level_from_tiles(109), 11)

    def test_level_progress(self):
        self.assertEqual(level_progress(14), (4, 10))
        self.assertEqual(level_progress(10), (10, 10))


class DuelTest(unittest.TestCase):
    def _profile(self, created_days_ago: float) -> Profile:
        p = Profile(name="我", color_id="red")
        p.created_at = time.time() - created_days_ago * 86400
        return p

    def _dog(self, level=1, age=10, urine=0) -> NearbyDog:
        return NearbyDog(id="npc", name="豆包", seed=1, color_id="blue",
                         lat=0.0, lon=0.0, level=level, age_days=age, urine=urine, coins=0)

    def test_all_advantages(self):
        profile = self._profile(100)
        dog = self._dog(level=1, age=10, urine=1)
        plan = make_plan(profile, dog, my_urine=10, my_tiles=11, now=time.time())
        self.assertEqual(plan.my_rate, 100.0)
        self.assertEqual(plan.winner, "me")
        self.assertEqual([r.winner for r in plan.rounds], ["me", "me", "me"])

    def test_rate_split(self):
        profile = self._profile(10)
        dog = self._dog(level=1, age=100, urine=10)
        plan = make_plan(profile, dog, my_urine=1, my_tiles=11, now=time.time())
        # 我赢等级(+30)，对方赢尿意(+20)与犬龄(+30)
        self.assertEqual(plan.my_points, 0.30)
        self.assertAlmostEqual(plan.my_rate, 37.5, places=1)
        self.assertAlmostEqual(plan.their_rate, 62.5, places=1)
        self.assertEqual(plan.winner, "them")

    def test_tie_tiebreak(self):
        profile = self._profile(10)
        dog = self._dog(level=1, age=10, urine=5)
        plan = make_plan(profile, dog, my_urine=5, my_tiles=1, now=time.time())
        self.assertEqual(plan.my_rate, 50.0)
        self.assertEqual(plan.their_rate, 50.0)
        self.assertIn(plan.winner, ("me", "them"))
        self.assertTrue(plan.tiebreak.startswith("加时"))

    def test_movement_bonus(self):
        profile = self._profile(10)
        dog = self._dog(level=1, age=100, urine=10)
        plan = make_plan(profile, dog, my_urine=1, my_tiles=11, now=time.time(),
                         movement_m=300.0)
        self.assertAlmostEqual(plan.my_base_rate, 37.5, places=1)
        self.assertAlmostEqual(plan.bonus_rate, 30.0, places=1)
        self.assertAlmostEqual(plan.my_rate, 67.5, places=1)
        self.assertEqual(plan.winner, "me")
        self.assertEqual(plan.movement_m, 300.0)

    def test_movement_bonus_can_flip_result(self):
        profile = self._profile(10)
        dog = self._dog(level=1, age=100, urine=10)
        without = make_plan(profile, dog, my_urine=1, my_tiles=11, now=time.time(),
                            movement_m=0.0)
        with_bonus = make_plan(profile, dog, my_urine=1, my_tiles=11, now=time.time(),
                               movement_m=400.0)
        self.assertEqual(without.winner, "them")
        self.assertEqual(with_bonus.winner, "me")

    def test_exclamation_marks(self):
        self.assertEqual(exclamation_marks(100.0), 0)
        self.assertEqual(exclamation_marks(105.0), 0)
        self.assertEqual(exclamation_marks(110.0), 1)
        self.assertEqual(exclamation_marks(129.9), 2)
        self.assertEqual(exclamation_marks(999.0), config.MAX_RATE_BANGS)
        self.assertNotIn("!", rate_text(100.0))
        self.assertIn("!", rate_text(120.0))


class TrackingTest(unittest.TestCase):
    def _square_session(self) -> RunSession:
        start = (30.0, 120.0)
        session = RunSession()
        session.start(now=1000.0)
        # 边长 60m 的正方形：北边中点出发，绕一圈回到起点 3m 内
        route = [start,
                 destination(start, 0.0, 30.0),
                 destination(start, 45.0, 42.4),
                 destination(start, 90.0, 30.0),
                 destination(start, 135.0, 42.4),
                 destination(start, 180.0, 30.0),
                 destination(start, 225.0, 42.4),
                 destination(start, 270.0, 30.0),
                 destination(start, 315.0, 42.4),
                 destination(start, 0.0, 3.0)]
        for i, p in enumerate(route):
            session.add_fix(p[0], p[1], now=1000.0 + i * 5)
        return session

    def test_closed_loop(self):
        session = self._square_session()
        self.assertLess(session.close_error_m, config.CLOSE_RADIUS_M)
        self.assertGreater(session.distance_m, 100.0)
        result = session.finish(now=1200.0)
        self.assertTrue(result.ok, result.reason)
        self.assertGreater(result.area_m2, 1000.0)

    def test_open_loop_rejected(self):
        session = RunSession()
        start = (30.0, 120.0)
        session.start(now=1000.0)
        for i in range(6):
            p = destination(start, 90.0, i * 20.0)
            session.add_fix(p[0], p[1], now=1000.0 + i * 5)
        result = session.finish(now=1100.0)
        self.assertFalse(result.ok)
        self.assertIn("起点", result.reason)

    def test_too_short_rejected(self):
        session = RunSession()
        start = (30.0, 120.0)
        session.start(now=1000.0)
        session.add_fix(start[0], start[1], now=1000.0)
        session.add_fix(start[0] + 0.0001, start[1], now=1005.0)
        result = session.finish(now=1010.0)
        self.assertFalse(result.ok)

    def test_stationary_jitter_filtered(self):
        session = RunSession()
        session.start(now=0.0)
        session.add_fix(30.0, 120.0, now=1.0)
        session.add_fix(30.000001, 120.0, now=2.0)  # 0.1m 抖动
        self.assertEqual(len(session.points), 1)


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "state.json")
        self.service = GameService(self.store)
        self.now = time.time()

    def tearDown(self):
        self.tmp.cleanup()

    def test_profile_created_with_random_color(self):
        self.assertIn(self.service.profile.color_id, COLOR_IDS)
        self.assertEqual(self.service.my_tiles, 0)
        self.assertEqual(self.service.my_level, 1)

    def test_add_loop_and_level_up(self):
        start = (30.0, 120.0)
        poly = [destination(start, b, 40.0) for b in range(0, 360, 30)]
        for i in range(10):
            self.service.add_loop(poly, self.now + i)
        self.assertEqual(self.service.my_tiles, 10)
        self.assertEqual(self.service.my_level, 1)
        self.service.add_loop(poly, self.now + 20)
        self.assertEqual(self.service.my_level, 2)
        self.assertIn("first_turf", self.service.profile.achievements)

    def test_pee_consumes_urine(self):
        self.service.refresh(self.now)
        before = self.service.my_urine(self.now)
        self.assertGreaterEqual(before, 1)
        t = self.service.pee(self.now)
        self.assertEqual(t.kind, "pee")
        self.assertEqual(self.service.my_urine(self.now), before - 1)

    def test_pee_without_urine(self):
        self.service.refresh(self.now)
        for _ in range(self.service.my_urine(self.now)):
            self.service.pee(self.now)
        with self.assertRaises(InsufficientUrine):
            self.service.pee(self.now)

    def test_movement_accumulates(self):
        self.service.set_fix(30.0, 120.0, accuracy=3.0)
        self.assertAlmostEqual(self.service.movement_m(), 0.0, places=3)
        self.service.set_fix(30.0, 120.001, accuracy=3.0)   # 约 96m
        self.assertGreater(self.service.movement_m(), 80.0)
        before = self.service.movement_m()
        self.service.set_fix(30.0, 120.001, accuracy=3.0)   # 原地不动
        self.assertAlmostEqual(self.service.movement_m(), before, places=3)
        # 瞬移不计入
        self.service.set_fix(40.0, 120.0, accuracy=3.0)
        self.assertAlmostEqual(self.service.movement_m(), before, places=3)

    def test_duel_records_movement_bonus(self):
        self.service.refresh(self.now)
        self.service.set_fix(30.0, 120.0, accuracy=3.0)
        self.service.set_fix(30.0, 120.001, accuracy=3.0)   # 约 96 m
        dog = NearbyDog(id="npc2", name="年糕", seed=2, color_id="green",
                        lat=30.0, lon=120.0, level=1, age_days=1, urine=0, coins=0)
        plan, record = self.service.duel_with(dog, self.now)
        self.assertGreater(record.movement_m, 80.0)
        self.assertAlmostEqual(record.movement_m, self.service.movement_m(), places=2)
        self.assertAlmostEqual(record.bonus_rate, round(self.service.movement_m() * 0.1, 1),
                               places=1)
        self.assertAlmostEqual(record.my_rate, plan.my_rate, places=2)

    def test_duel_awards_coin(self):
        self.service.refresh(self.now)
        dog = NearbyDog(id="npc1", name="年糕", seed=2, color_id="green",
                        lat=30.0, lon=120.0, level=1, age_days=1, urine=0, coins=0)
        coins = self.service.profile.coins
        plan, record = self.service.duel_with(dog, self.now)
        self.assertEqual(record.winner, plan.winner)
        if plan.winner == "me":
            self.assertEqual(self.service.profile.coins, coins + 1)
        else:
            self.assertEqual(self.service.profile.coins, coins)

    def test_incoming_flow(self):
        self.service.refresh(self.now)
        challenge = self.service.maybe_challenge(self.now, force=True)
        self.assertIsNotNone(challenge)
        self.assertIsNotNone(self.service.incoming)
        result = self.service.respond_incoming(True, self.now)
        self.assertIsNotNone(result)
        self.assertIsNone(self.service.incoming)

    def test_persistence(self):
        self.service.refresh(self.now)
        self.service.pee(self.now)
        self.service.set_color("purple")
        name = self.service.profile.name
        again = GameService(Store(Path(self.tmp.name) / "state.json"))
        self.assertEqual(again.profile.color_id, "purple")
        self.assertEqual(again.profile.name, name)
        self.assertEqual(len(again.territories), 1)

    def test_rename_and_reset(self):
        self.service.rename("大魔王")
        self.assertEqual(self.service.profile.name, "大魔王")
        self.service.reset()
        self.assertEqual(self.service.my_tiles, 0)


class SocialTest(unittest.TestCase):
    def test_deterministic_same_day(self):
        center = (30.0, 120.0)
        now = ts(2026, 12, 9, 12, 0, 0)
        a = social.generate_nearby(center, now, 6)
        b = social.generate_nearby(center, now, 6)
        self.assertEqual([d.name for d in a], [d.name for d in b])
        self.assertEqual([d.id for d in a], [d.id for d in b])
        self.assertEqual(len({d.name for d in a}), len(a))
        self.assertEqual(len({d.color_id for d in a}), len(a))

    def test_distances_sorted(self):
        dogs = social.generate_nearby((30.0, 120.0), time.time(), 8)
        distances = [d.distance_m for d in dogs]
        self.assertEqual(distances, sorted(distances))
        self.assertTrue(all(d > 0 for d in distances))


class TerritoryModelTest(unittest.TestCase):
    def test_pee_polygon(self):
        p = Profile(name="我", color_id="orange")
        t = Territory.from_pee(p, (30.0, 120.0))
        self.assertEqual(t.kind, "pee")
        self.assertAlmostEqual(t.area_m2, config.PEE_AREA_M2, delta=config.PEE_AREA_M2 * 0.05)

    def test_loop_polygon(self):
        p = Profile(name="我", color_id="blue")
        pts = [destination((30.0, 120.0), b, 50.0) for b in range(0, 360, 20)]
        t = Territory.from_loop(p, pts)
        self.assertAlmostEqual(t.area_m2, math.pi * 50 * 50, delta=400)


class StorageTest(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            store = Store(path)
            store.load()
            store.data["profile"] = Profile(name="阿汪", color_id="green").to_dict()
            store.data["territories"] = [Territory.from_pee(
                Profile(name="阿汪"), (30.0, 120.0)).to_dict()]
            store.save()
            store.save()
            again = Store(path)
            again.load()
            self.assertEqual(again.data["profile"]["name"], "阿汪")
            self.assertEqual(len(again.data["territories"]), 1)
            self.assertTrue(path.with_suffix(".bak.json").exists())

    def test_corrupted_file_recovers(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            path.write_text("{not json", encoding="utf-8")
            store = Store(path)
            store.load()
            self.assertIsNotNone(store.load_error)
            self.assertEqual(store.data["territories"], [])
            self.assertTrue(Path(tmp, "state.broken.json").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
