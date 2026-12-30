"""ACARS tests on made-up flights (no MSFS, no internet).

    .venv/Scripts/python -m unittest tests.test_acars -v
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "visualisation")]
for k in ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD"):
    os.environ.setdefault(k, "")

import acars_api  # noqa: E402
import dispatch_board as db  # noqa: E402
from src.acars import plan as plans, score as scoring, tracker as T  # noqa: E402
from src.economy.dispatch import session_options  # noqa: E402
from src.economy.engine import World  # noqa: E402
from src.economy.state import Company  # noqa: E402

DEP, ARR = [52.8311, -1.3281], [41.8003, 12.2389]        # EGNX, LIRF
WORLD = World()


def flight(dep=DEP, arr=ARR, air_s=3600, fuel=12000.0, burn=1.0, zfw=60000.0, bounce=False, touch=False,
           bump=False, end=None, rate=1.0, frames=False, step=1):
    """Samples of a whole flight: gate, taxi, flight, taxi, parked with engines off."""
    out, t, end = [], [0.0], end or arr
    f = [fuel]

    def add(lat, lon, alt, gs, og, pb, eng, vs=0.0, dt=step):
        t[0] += dt
        f[0] -= burn * dt if eng else 0
        out.append({"k": "s", "t": t[0], "seg": 1, "lat": lat, "lon": lon, "alt": alt, "agl": alt, "gs": gs, "ias": gs,
                    "vs": vs, "fuel": f[0], "gw": zfw + f[0], "rate": rate, "slew": 0, "og": og, "pb": pb, "eng": eng})

    for _ in range(30):
        add(*dep, 0, 0, 1, 1, 0)
    for _ in range(300):
        add(*dep, 0, 10, 1, 0, 2)                         # out at 31 s
    if bump:
        add(*dep, 3, 90, 0, 0, 2)
        add(*dep, 0, 95, 1, 0, 2)
    n = air_s // step
    for i in range(n):
        k = i / n
        alt = min(33000, 100 + i * step * 40, 60 + (n - i) * step * 30)
        add(dep[0] + (end[0] - dep[0]) * k, dep[1] + (end[1] - dep[1]) * k, alt, 450, 0, 0, 2,
            vs=2000 if i < n / 4 else -1500 if i > 3 * n / 4 else 0)
    if touch:
        for _ in range(2):
            add(*end, 0, 130, 1, 0, 2)
        for _ in range(200):
            add(*end, 1500, 180, 0, 0, 2)
    if bounce:
        add(*end, 0, 130, 1, 0, 2)
        for _ in range(2):
            add(*end, 5, 128, 0, 0, 2)
    for _ in range(300):
        add(*end, 0, 15, 1, 0, 2)
    for _ in range(20):
        add(*end, 0, 0, 1, 1, 2)
    for _ in range(20):
        add(*end, 0, 0, 1, 1, 0)
    if frames:
        on = next(x["t"] for x, y in zip(out[1:], out) if x["og"] and not y["og"])
        for i in range(-60, 60):
            out.append({"k": "f", "t": on + i / 30, "g": 1.0 if i < 0 else 1.42 if i == 2 else 1.1,
                        "vs": -180 if i < 0 else 0, "agl": max(0, -i / 5), "og": 1 if i >= 0 else 0})
    return out


def run(samples):
    s = T.replay([x for x in samples if x["k"] == "s"], DEP, ARR)
    return s, T.summary(s, WORLD.airports, ("EGNX", "LIRF"))


class Tracking(unittest.TestCase):
    def test_normal_flight(self):
        s, r = run(flight())
        self.assertEqual(s["phase"], "in")
        self.assertEqual(s["times"], {"out": 31, "off": 331, "on": 3931, "in": 4231})
        self.assertAlmostEqual(r["block_hours"], 4200 / 3600, 2)
        self.assertEqual(r["fuel_kg"], 4200)
        self.assertEqual((r["zfw_kg"], r["landed_at"], r["diverted"], r["flags"]), (60000, "LIRF", False, []))

    def test_bump_is_not_a_takeoff_and_bounce_is_one_landing(self):
        s, r = run(flight(bump=True, bounce=True))
        self.assertEqual(s["times"]["off"], 333)          # after the bump
        self.assertEqual((s["times"]["on"], r["bounces"], r["touch_and_go"]), (3933, 1, 0))

    def test_touch_and_go_continues(self):
        s, r = run(flight(touch=True))
        self.assertEqual((s["phase"], r["touch_and_go"], r["bounces"]), ("in", 1, 0))
        self.assertEqual(s["times"]["on"], 4133)

    def test_live_samples_every_15_s_agree(self):
        full = flight(bounce=True)
        live = [x for i, x in enumerate(full) if i % 15 == 0 or any(x[k] != full[i - 1][k] for k in ("og", "pb", "eng"))]
        a, b = run(full)[1], run(live)[1]
        self.assertAlmostEqual(a["block_hours"], b["block_hours"], 2)
        self.assertAlmostEqual(a["fuel_kg"], b["fuel_kg"], delta=20)

    def test_diversion(self):
        ap = WORLD.airports["LEMD"] if "LEMD" in WORLD.airports else WORLD.airports["EDDP"]
        _, r = run(flight(end=[ap["lat"], ap["lon"]]))
        self.assertTrue(r["diverted"])
        self.assertIn("not LIRF", r["flags"][-1])

    def test_crash_and_resume_nearby(self):
        x = flight()
        a, b = x[:2000], [dict(y, seg=2, t=y["t"] - 60) for y in x[2060:]]
        s, r = run(a + b)
        self.assertEqual(s["phase"], "in")
        self.assertAlmostEqual(r["block_hours"], 4140 / 3600, 2)
        self.assertEqual(len(r["flags"]), 1)

    def test_crash_and_start_again_or_elsewhere(self):
        x = flight()
        s, r = run(x[:2000] + [dict(y, seg=2, t=y["t"] + 2000) for y in x])
        self.assertAlmostEqual(r["block_hours"], 4200 / 3600, 2)
        s, _ = run(x[:2000] + [dict(y, seg=2) for y in x[-60:]])
        self.assertEqual(s["phase"], "interrupted")

    def test_refuelling_and_jump_are_flagged(self):
        x = flight()
        y = x[:1500] + [dict(z, fuel=z["fuel"] + 3000) for z in x[1500:]]
        _, r = run(y)
        self.assertAlmostEqual(r["fuel_kg"], 4200, delta=2)
        self.assertIn("fuel was added during the flight", r["flags"])
        _, r = run(x[:1000] + [dict(z, t=z["t"] - 1000) for z in x[2000:]])
        self.assertIn("the aircraft jumped to another position", r["flags"])

    def test_label_ignores_short_height_changes(self):
        def at(t, alt, vs=0.0, agl=None):
            return {"t": t, "seg": 1, "lat": 60.0, "lon": 11.0, "alt": alt, "agl": alt if agl is None else agl, "gs": 0, "ias": 280, "vs": vs,
                    "fuel": 9000.0, "gw": 60000.0, "rate": 8.0, "slew": 0, "og": 0, "pb": 0, "eng": 2}
        s, seen = T.new_state([60, 11], [60, 11]), []
        def go(xs):
            for x in xs:
                T.feed(s, x)
                if not seen or seen[-1] != T.label(s):
                    seen.append(T.label(s))
        go(at(i, 1000 + i * 30, 1800) for i in range(0, 1001, 10))                 # to 31,000 ft
        go(at(1000 + i, 31000 + (40 if i % 40 else -40), -350 if i % 40 else 350) for i in range(20, 2000, 20))
        go(at(3000 + i, 31000 - i * 25, -1500) for i in range(0, 1001, 10))        # to 6,000 ft
        go(at(4000 + i, 6000) for i in range(10, 300, 10))                         # level for a while: still coming down
        go(at(4300 + i, 6000 - i * 12, -720) for i in range(0, 480, 10))
        self.assertEqual(seen, ["Climb", "Cruise", "Descent", "Approach"])

    def test_bad_input(self):
        self.assertIsNone(T.clean({"t": 1}))
        self.assertIsNone(T.clean(dict(flight()[0], lat=float("nan"))))
        self.assertIsNone(T.clean(dict(flight()[0], lat=200)))
        with self.assertRaises(ValueError):
            T.read_recording(b"not gzip")
        self.assertFalse(T.feed(T.new_state(DEP, ARR), dict(T.clean(flight()[0]), lat=0, lon=0)))


class Plans(unittest.TestCase):
    P = {"o": "EGNX", "d": "LIRF", "profile": "1_2", "made_at": 1000.0, "cargo_kg": 20000}

    def check(self, **k):
        a = dict({"o": "EGNX", "d": "LIRF", "profile": "1_2", "payload_kg": 20000, "now": 2000}, **k)
        return plans.check_plan(self.P, **a)

    def test_rules(self):
        self.assertEqual(self.check(), ("", 0))
        self.assertIn("not LIRF-EGNX", self.check(o="LIRF", d="EGNX")[0])
        self.assertIn("another aircraft", self.check(profile="9")[0])
        self.assertIn("hours old", self.check(now=1000 + 25 * 3600)[0])
        self.assertIn("more than", self.check(payload_kg=15000)[0])
        self.assertEqual(self.check(payload_kg=23000), ("", 3000))

    def test_pounds_and_no_fallback(self):
        ofp = {"params": {"units": "lbs", "time_generated": "2026-12-22T22:16:20Z", "static_id": "X"},
               "aircraft": {"internal_id": "1_2"}, "origin": {"icao_code": "EGNX"}, "destination": {"icao_code": "LIRF"},
               "atc": {}, "general": {}, "times": {"est_block": "03:23:58"},
               "fuel": {"taxi": "500", "enroute_burn": "10000", "plan_ramp": "20000"},
               "weights": {"cargo": "44092", "est_zfw": "130000"}}
        p = plans.from_ofp(ofp)
        self.assertEqual((p["cargo_kg"], p["block_hours"]), (20000, 3.399))
        r = mock.Mock(status_code=400, text='{"error":"NO_OFP_FOUND"}', ok=False)
        with mock.patch.object(plans.requests, "get", return_value=r) as get:
            self.assertIsNone(plans.read_plan("X", mock.Mock()))
        self.assertEqual(get.call_count, 1)               # never asks for the latest plan instead


class Rules(unittest.TestCase):
    """The user's economy decisions of 2026-12-23."""

    def test_opening_a_session_is_free_and_customers_pay_after_3_days(self):
        co = Company.new(seed=3, path=Path(tempfile.mkdtemp()) / "w.json", world=WORLD)
        self.addCleanup(shutil.rmtree, co.path.parent, True)
        cash = co.e.cash
        co.start_session()
        self.assertEqual(co.e.cash, cash)
        co.e.receivables = [(co.e.day + 3, 1000.0, 50.0)]
        for paid in (0, 0, 950):
            co.skip()
            co.start_session()
            self.assertEqual(co.e.cash - cash, paid)

    def test_money_already_owed_moves_to_3_days(self):
        co = Company.new(seed=3, path=Path(tempfile.mkdtemp()) / "w.json", world=WORLD)
        self.addCleanup(shutil.rmtree, co.path.parent, True)
        co.e.day, co.e.receivables = 5, [(6, 1.0, 0.0), (19, 2.0, 0.0)]
        co.save()
        self.assertEqual([r[0] for r in Company.load(co.path, world=WORLD).e.receivables], [6, 8])

    def test_board_lists_single_runs_and_the_player_builds_trips(self):
        from src.economy.dispatch import custom_mission, remote_runs
        trips = 0
        for seed in range(3):
            co = Company.new(seed=seed, path=Path(tempfile.mkdtemp()) / "w.json", world=WORLD)
            self.addCleanup(shutil.rmtree, co.path.parent, True)
            co.start_session()
            e, seen = co.e, set()
            for m, d in session_options(e):
                self.assertTrue(d["here"] and (m.charter or len(m.legs) == 1))
                self.assertEqual(m.legs[0].o, m.airframe.location)
                if not m.charter:
                    self.assertNotIn((d["code"], d["route"]), seen)
                    seen.add((d["code"], d["route"]))
            for m, d in remote_runs(e):
                self.assertFalse(d["here"])
                self.assertEqual(len(m.legs), 1)
                self.assertFalse(any(a.location == m.legs[0].o and a.code == d["code"] for a in e.available()))
                self.assertNotIn((d["code"], d["route"]), seen)
                with self.assertRaises(ValueError):          # not without an aircraft there
                    co.accept(m)
                if d["position"]:                            # what the card promises is what the trip gives
                    _, x, err = custom_mission(e, d["position"]["airframe"], [m.legs[0].o, m.legs[0].d])
                    self.assertEqual((err, x["profit"]), ("", d["position"]["profit"]))
                    trips += 1
            self.assertIsNone(co.mission)
        self.assertGreater(trips, 20)


class Score(unittest.TestCase):
    """The pilot score, on a made-up flight that breaks one rule at a time."""
    PLAN = {"block_hours": 2.0, "fuel_kg": 5000, "ramp_fuel_kg": 12000, "zfw_kg": 60000, "cargo_kg": 20000, "carried_kg": 20000}
    SPEC = {"mtow_kg": 79000, "mlw_kg": 66300}

    def fly(self, change=None, frames=None, **rec):
        """Gate 0-600 s, roll to 640, climb to 30,000 ft, down again, touchdown at 7000, parked at 7600."""
        xs = []
        for t in range(-60, 7700):
            air = 640 <= t < 7000
            h = 0 if not air else min(30000, (t - 640) * 30, (7000 - t) * 12)
            vs = 0 if not air or h == 30000 else 1800 if t < 3000 else -720
            gs = 0 if t < 60 or t >= 7600 else 20 if t < 600 else (t - 600) * 3.5 + 20 if t < 640 else 300 if 10000 < h \
                else 160 if air else max(15, 140 - (t - 7000) * 3)
            x = {"k": "s", "t": t, "seg": 1, "w": t, "lat": 50.0, "lon": 5.0 + max(0, t) / 9000, "alt": h + 100, "agl": h, "gs": gs,
                 "ias": 140 if h < 3000 else 240 if h < 9900 else 290, "vs": vs, "fuel": 12000 - max(0, min(t, 7600)) * 0.65,
                 "gw": 70000 - max(0, t) * 0.65, "rate": 1, "slew": 0, "og": not air, "pb": t < 60 or t >= 7600,
                 "eng": 2 if 0 <= t < 7610 else 0, "hdg": 90 if t < 7060 else 180, "bank": 0, "pitch": -3,
                 "qnh": 1013 if h > 8000 else 1020, "wind": 5, "wdir": 90, "gear": int(t < 645 or t > 6700),
                 "flaps": 5 if t < 720 else 30 if 6750 < t < 7100 else 0, "nav": int(t > -30), "bcn": int(-20 < t < 7640),
                 "stb": int(590 < t < 7050), "ldg": int(590 < t < 1040 or 6100 < t < 7050), "stall": 0, "over": 0}
            if 390 <= t < 430:                       # a tight corner while taxiing out, there and back
                x.update(gs=12, hdg=90 + 8 * max(0, 9 - abs(t - 409)))
            x.update((change(t, h) if change else None) or {})
            xs.append(x)
        fr = frames or [{"k": "f", "t": 6994 + i / 30, "g": 1.2 if i == 181 else 1.0, "vs": -150, "agl": max(0, 60 - i / 3), "bank": 1,
                         "pitch": -3, "ias": 138, "gs": 138, "og": i >= 181} for i in range(300)]
        r = {"times": {"out": 60, "off": 640, "on": 7000, "in": 7600}, "fuel_kg": 5000, "block_hours": 2.0, "zfw_kg": 60000,
             "bounces": 0, "diverted": False, "landed_at": "EGNX", "flags": []}
        r.update(rec)
        return scoring.score(xs, fr, {"plan": self.PLAN, "recorded": r, "landing": T.landing(fr, 7000), "source": "ACARS"},
                             self.SPEC, "B738F", True)

    def part(self, s, rule):
        return next(x["earned"] for p in s["phases"] for x in p["rules"] if x["id"] == rule)

    def test_clean_flight_gets_every_measured_point(self):
        s = self.fly()
        self.assertEqual([(x["name"], x["text"]) for p in s["phases"] for x in p["rules"] if x["earned"] not in (None, x["points"])], [])
        self.assertEqual((s["total"], s["possible"], s["notes"]), (100, 80, []))
        self.assertTrue(all(x["ok"] is not False for x in s["experiments"] if x["id"] != "rotation"), s["experiments"])

    def test_every_rule_marked_ready_has_a_check(self):
        s, r = self.fly(), scoring.rules()
        got = {x["id"] for p in s["phases"] for x in p["rules"] if x["earned"] is not None}
        self.assertEqual(got, {x["id"] for p in r["phases"] for x in p["rules"] if x["state"] == "ready"})
        ids = [x["id"] for g in r["phases"] + r["experimental"] for x in g["rules"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertNotIn("{", json.dumps([[x.get(k, "") for k in ("full", "part", "how", "limit")]
                                          for g in r["phases"] + r["experimental"] for x in g["rules"]]))

    def test_each_breach_costs_its_own_rule(self):
        low = lambda t, h: 0 < h < 900 and t > 3000
        for rule, want, change, rec in (
                ("beacon", 0, lambda t, h: {"bcn": int(500 < t < 7640)}, {}),
                ("nav", 0, lambda t, h: {"nav": int(t > 200)}, {}),
                ("taxi", 1, lambda t, h: {"gs": 33} if 200 < t < 260 else None, {}),
                ("taxi", 0, lambda t, h: {"gs": 40} if 200 < t < 260 else None, {}),
                ("to_flaps", 0, lambda t, h: {"flaps": 0} if t < 720 else None, {}),
                ("to_lights", 1, lambda t, h: {"stb": int(700 < t < 7050)}, {}),
                ("gear_up", 1, lambda t, h: {"gear": 1} if t < 665 else None, {}),
                ("speed_10k", 1.5, lambda t, h: {"ias": 260} if 5000 < h < 9000 else None, {}),
                ("speed_10k", 0, lambda t, h: {"ias": 290} if 5000 < h < 9000 else None, {}),
                ("ldg_10k", 0.5, lambda t, h: {"ldg": 1} if 1000 < t < 1500 else None, {}),
                ("std", 0, lambda t, h: {"qnh": 1020} if t < 3000 else None, {}),
                ("turns", 0.5, lambda t, h: {"gs": 18} if 390 <= t < 430 else None, {}),
                ("turns", 0, lambda t, h: {"gs": 24} if 390 <= t < 430 else None, {}),
                ("height_loss", 0, lambda t, h: {"alt": h - 100} if 740 < t < 760 else None, {}),
                ("cdo", 0.5, lambda t, h: {"vs": 0} if 5000 < t < 5200 else None, {}),
                ("cdo", 0, lambda t, h: {"vs": 0} if 5000 < t < 5400 else None, {}),
                ("braking", 0, lambda t, h: {"gs": max(15, 140 - (t - 7000) * 12)} if 7000 <= t < 7060 else None, {}),
                ("braking", 1, lambda t, h: {"gs": max(15, 140 - (t - 7000) * 9.6)} if 7000 <= t < 7060 else None, {}),
                ("warnings", 0, lambda t, h: {"stall": 1} if t == 3000 else None, {}),
                ("gentle", 1, lambda t, h: {"bank": 36} if 3000 < t < 3010 else None, {}),
                ("config", 3, lambda t, h: {"flaps": 25} if 6750 < t < 6930 else None, {}),
                ("app_speed", 3, lambda t, h: {"ias": 165} if low(t, h) and h > 700 else None, {}),
                ("app_sink", 3, lambda t, h: {"vs": -1300} if low(t, h) and h > 700 else None, {}),
                ("app_bank", 1.5, lambda t, h: {"bank": 12} if low(t, h) and 200 < h < 300 else None, {}),
                ("bounce", 1, None, {"bounces": 1}),
                ("arrive", 0, None, {"diverted": True}),
                ("load", 0, None, {"zfw_kg": 50000}),
                ("fuel_plan", 1, None, {"fuel_kg": 5400}),
                ("time_plan", 0, None, {"block_hours": 2.6}),
                ("engines", 0.5, lambda t, h: {"eng": 0} if t < 580 else None, {}),
                ("rate", 0, lambda t, h: {"rate": 4} if low(t, h) else None, {})):
            with self.subTest(rule=rule, want=want):
                s = self.fly(change, **rec)
                self.assertEqual(self.part(s, rule), want)
                self.assertLess(s["total"], 100)
                hurt = {x["id"] for p in s["phases"] for x in p["rules"] if x["earned"] not in (None, x["points"])}
                self.assertEqual(hurt, {rule})

    def test_saving_fuel_and_time_costs_nothing(self):
        self.assertEqual(self.fly(fuel_kg=3000, block_hours=1.2)["total"], 100)

    def test_unstable_approach_and_crash(self):
        s = self.fly(lambda t, h: {"vs": -1500} if t > 3000 and 300 < h < 900 else None)
        self.assertIn("Unstable at 500 ft (descent rate)", s["notes"][0])
        self.assertEqual(next(p["earned"] for p in s["phases"] if p["name"] == "Approach"), (21 - 6) / 2)
        hard = [{"k": "f", "t": 6994 + i / 30, "g": 3.4 if i == 181 else 1.0, "vs": -900, "agl": 5, "bank": 0, "pitch": -2,
                 "ias": 138, "gs": 138, "og": i >= 181} for i in range(300)]
        self.assertEqual(self.fly(frames=hard)["total"], 0)

    def test_a_low_go_around_costs_nothing(self):
        # sinks to 400 ft far too fast with the gear up, climbs back to 2,000 ft, then the normal approach
        def change(t, h):
            if 6200 <= t < 6500:
                a = max(400, 6000 - (t - 6200) * 40) if t < 6400 else 400 + (t - 6400) * 50
                return {"alt": a + 100, "agl": a, "vs": -2400 if t < 6340 else 3000}
        s = self.fly(change)
        self.assertEqual((s["total"], self.part(s, "cdo")), (100, None))

    def test_no_score(self):
        self.assertIn("slew", self.fly(flags=["slew mode was used"])["none"])
        self.assertIn("gap", self.fly(lambda t, h: {"seg": 2} if t > 6950 else None)["none"])
        self.assertIn("by hand", scoring.score([], [], {"recorded": {"flags": []}, "source": "by hand"}, self.SPEC, "B738F", True)["none"])

    def test_a_switch_that_never_moved_is_left_out(self):
        s = self.fly(lambda t, h: {"nav": 0, "ldg": 0})
        self.assertIsNone(self.part(s, "nav"))
        self.assertIsNone(self.part(s, "ldg_10k"))
        self.assertEqual((s["total"], self.part(s, "to_lights")), (100, 2))


class Restarting(unittest.TestCase):
    """What MSFS shows after a crash, while loading and in its menu (seen 2026-12-24 and -26)."""
    MENU = {"lat": 0.0, "lon": 90.000323, "alt": 231, "agl": 200.3, "gs": 0, "og": 0, "pb": 0, "eng": 0, "fuel": 81317.7}
    SEATTLE = {"lat": 47.5, "lon": -122.3, "alt": 130, "agl": 0, "gs": 0, "og": 1, "pb": 0, "eng": 0, "fuel": 17000.0}

    def loading(self, t, seg=1):
        base = flight()[0]
        return ([dict(base, **self.MENU, t=t + i, seg=seg) for i in range(1, 30)]
                + [dict(base, **self.SEATTLE, t=t + i, seg=seg) for i in range(30, 60)]
                + [dict(base, **self.MENU, t=t + i, seg=seg) for i in range(60, 90)])

    def test_released_before_msfs_starts(self):
        s, r = run(self.loading(0)[:29] + [dict(x, t=x["t"] + 90) for x in flight()])
        self.assertEqual((s["phase"], r["flags"]), ("in", []))
        self.assertAlmostEqual(r["block_hours"], 4200 / 3600, 2)

    def test_continues_after_loading_other_places_first(self):
        x = flight()
        for seg in (1, 2):                                 # MSFS stayed open, or was started again
            cut, more = x[:2000], [dict(y, seg=seg, t=y["t"] + 100) for y in x[2010:]]
            s, r = run(cut + self.loading(cut[-1]["t"], seg)[:60])
            self.assertEqual((s["phase"], s["last"]["alt"]), ("interrupted", cut[-1]["alt"]))
            rec = cut + self.loading(cut[-1]["t"], seg) + more
            s, r = run(rec)
            self.assertEqual((s["phase"], len(r["flags"]), r["landed_at"]), ("in", 1, "LIRF"))
            self.assertAlmostEqual(r["block_hours"], 4190 / 3600, 2)       # the loading isn't counted
            tidy = T.without_skips(rec, r["skips"])
            self.assertFalse([y for y in tidy if y["lon"] < -100 or T.in_menu(y)])
            self.assertEqual(T.replay(tidy, DEP, ARR)["times"], s["times"])

    def test_fuel_shown_while_the_aircraft_is_unloaded(self):
        x = flight()
        last = x[2000]
        s, r = run(x[:2000] + [dict(last, fuel=81318.1)])
        self.assertEqual((s["last"]["fuel"], r["flags"]), (x[1999]["fuel"], []))
        s, r = run(x[:2000] + [dict(y, fuel=y["fuel"] + 9000) for y in x[2000:]])       # really refuelled
        self.assertIn("fuel was added during the flight", r["flags"])

    def test_starts_again_from_the_gate(self):
        x = flight()
        for between in ([], self.loading(2000)):           # with and without passing the menu
            s, r = run(x[:2000] + between + [dict(y, t=y["t"] + 2100) for y in x])
            self.assertEqual((s["phase"], len(r["flags"])), ("in", 1))
            self.assertAlmostEqual(r["block_hours"], 4200 / 3600, 2)

    def test_quitting_after_landing_keeps_the_landing(self):
        x = flight()
        s, r = run(x[:4100] + self.loading(4100) + [dict(y, t=y["t"] + 4200) for y in x[:20]])
        self.assertEqual((s["phase"], s["held"], s["times"]["on"]), ("interrupted", "on", 3931))


class UrgentExpress(unittest.TestCase):
    """Small premium loads that give the RJ100 work (market.urgent_express)."""

    def test_rj100_gets_paying_runs(self):
        co = Company.new(seed=3, path=Path(tempfile.mkdtemp()) / "w.json", world=WORLD)
        self.addCleanup(shutil.rmtree, co.path.parent, ignore_errors=True)
        e, paying = co.e, 0
        next(a for a in e.airframes if a.code == "RJ1HQT").location = "EGNX"
        for _ in range(30):
            e.start_day()
            paying += any(d["code"] == "RJ1HQT" and d["kind"] == "cargo" and d["profit"] > 0
                          for _, d in session_options(e))
        self.assertGreater(paying, 5)


class Board(unittest.TestCase):
    """The API and the money, with SimBrief faked."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        co = Company.new(seed=7, path=self.dir / "w.json", world=WORLD)
        co.start_session()
        m, _ = next((m, d) for m, d in session_options(co.e) if m.legs[0].payload_kg > 0 and not m.charter
                    and d["code"] in ("B772F", "MD11F") and d["legs"][0]["nm"] < 1000)
        # the made-up flight takes an hour or two: less than a widebody's minimum hire
        co.accept(m)
        db.STATE.update(co=co, options={}, options_day=None)
        acars_api.CONTACT.update(at=0.0, sim=False, title="", flown=0.0)
        self.co, self.c, self.x = co, db.app.test_client(), co.mission["legs"][0]

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def plan(self, **k):
        af, x = self.co._airframe(), self.co.mission["legs"][self.co.next_leg()]
        p = {"static_id": "S", "made_at": time.time(), "profile": af.spec["simbrief_profile_id"], "o": x["o"], "d": x["d"],
             "callsign": "NWC1", "route": "DCT", "cruise_ft": 33000, "block_hours": 1.5, "fuel_kg": 5000,
             "ramp_fuel_kg": 12000, "cargo_kg": round(x["payload_kg"]), "zfw_kg": 60000, "url": "u"}
        return dict(p, **k)

    def post(self, path, body=None, code=200):
        r = self.c.post(path, json=body or {})
        self.assertEqual(r.status_code, code, r.text[:300])
        return r.json

    def released(self, **k):
        self.assertEqual(self.co.set_plan(self.plan(**k)), "")
        self.post("/api/flight/release", {"leave_behind": True})
        return self.co.flight["id"]

    def ap(self, i):
        a = WORLD.airports[i]
        return [a["lat"], a["lon"]]

    def test_no_plan_no_flight(self):
        self.assertIn("SimBrief plan", self.post("/api/flight/release", code=400)["error"])
        self.assertEqual(self.c.post("/api/leg", json={}).status_code, 404)       # the old way is gone
        self.assertIn("hours old", self.co.set_plan(self.plan(made_at=time.time() - 90000)))
        self.assertIsNone(self.co.leg_plan())

    def test_plan_grows_old_before_release(self):
        self.co.set_plan(self.plan())
        self.co.mission["plan"]["made_at"] -= 90000
        self.assertIn("hours old", self.post("/api/flight/release", code=400)["error"])

    def test_less_cargo_needs_a_yes(self):
        full = self.x["payload_kg"]
        self.co.set_plan(self.plan(cargo_kg=round(full / 2)))
        self.assertIn("leaving it behind", self.post("/api/flight/release", code=400)["error"])
        self.post("/api/flight/release", {"leave_behind": True})
        r = self.post("/api/flight/file", {"by_hand": True, "note": "test"})
        self.assertAlmostEqual(self.co.e.receivables[-1][1], self.x["revenue_usd"] / 2, delta=self.x["revenue_usd"] * 0.01)
        self.assertEqual(r["board"]["flights"][-1]["source"], "by hand")

    def test_recorded_flight_settles_on_actuals(self):
        fid = self.released()
        for bad in ("/api/session/end", "/api/skip", "/api/abandon"):
            self.assertIn("released", self.post(bad, code=400)["error"])
        samples = flight(self.ap(self.x["o"]), self.ap(self.x["d"]), air_s=7200, frames=True)
        live = [x for i, x in enumerate(samples) if x["k"] == "s" and i % 15 == 0]
        self.assertFalse(self.c.get("/api/acars/flight?sim=1&title=PMDG").json["want_recording"])
        self.post("/api/acars/live", {"flight": fid, "seq": 100, "title": "PMDG 737-800", "samples": live[:100]})
        fuel = self.co.flight["track"]["last"]["fuel"]
        self.post("/api/acars/live", {"flight": fid, "seq": 100, "samples": live[100:200]})    # a repeat: ignored
        self.assertEqual(self.co.flight["track"]["last"]["fuel"], fuel)
        self.assertIn("isn't finished", self.post("/api/flight/file", code=400)["error"])
        self.assertIn("in the air", self.post("/api/flight/cancel", code=400)["error"])
        db.STATE["co"] = self.co = Company.load(self.dir / "w.json", world=WORLD)              # the cloud restarts
        a = self.post("/api/acars/live", {"flight": fid, "seq": len(live), "samples": live[100:]})
        self.assertTrue(a["want_recording"])
        r = self.c.post(f"/api/acars/recording?flight={fid}", data=T.pack(samples))
        self.assertFalse(r.json["want_recording"])
        v = self.c.get("/api/flight").json["flight"]
        self.assertEqual((v["phase"], v["final"]), ("in", True))
        self.assertEqual(v["recorded"]["landing"], {"g": 1.42, "fpm": -180})
        self.assertAlmostEqual(v["start"]["block_hours"], 7800 / 3600, 2)
        self.assertIn("reason", self.post("/api/flight/file", {"fuel_kg": 6000}, 400)["error"])
        cash = self.co.e.cash
        want = self.co.e.leg_result(self.co._airframe(), self.co._leg(self.co.mission["legs"][0]), self.x["revenue_usd"],
                                    {"block_hours": v["start"]["block_hours"], "fuel_kg": 7800})
        r = self.post("/api/flight/file")
        top = self.co.minimum_hire                         # a short mission: the minimum hire is charged too
        self.assertGreater(top, 0)
        self.assertAlmostEqual(r["profit"], want.profit - top, delta=2)
        self.assertEqual(self.co.e.history[-1]["profit"], r["profit"])
        self.assertLess(self.co.e.cash, cash)
        self.assertEqual(self.co.e.airframes and next(a for a in self.co.e.airframes if a.name == r["board"]["flights"][-1]["airframe"]).location,
                         self.x["d"])
        rep = self.c.get(f"/api/flights/{fid}").json
        self.assertGreater(len(rep["track"]), 100)
        m, ch = rep["money"], rep["chart"]
        self.assertAlmostEqual(m["revenue"] - sum(m[k] for k in ("commission", "hire", "fuel", "fees", "insurance", "minimum_hire")),
                               m["profit"], delta=4)
        self.assertAlmostEqual(ch["points"][-1][0], 7800, delta=2)
        self.assertLessEqual(len(ch["points"]), 245)
        self.assertEqual(ch["rates"], [[1.0, 0, ch["points"][-1][0]]])
        self.assertGreater(len(ch["touch"]), 10)
        self.assertGreater(rep["score"]["total"], 0)       # these samples hold no switches: those rules are left out
        self.assertLess(rep["score"]["possible"], 80)
        self.assertEqual((rep["score"]["flight_no"], self.co.flights[-1]["score"]["total"]), (1, rep["score"]["total"]))
        # a report filed before summaries existed is completed from the ledger, once
        f, row = self.dir / "flights" / fid / "report.json", self.co.flights[-1]
        f.write_text(json.dumps({k: v if k != "profit" else v + round(top) for k, v in rep.items()
                                 if k not in ("money", "company", "chart", "done", "leg", "legs")}), encoding="utf-8")
        row["profit"] += round(top)
        self.co.e.history[-1]["profit"] += round(top)
        for _ in range(2):
            again = self.c.get(f"/api/flights/{fid}").json
            self.assertEqual((row["profit"], self.co.e.history[-1]["profit"]), (r["profit"], r["profit"]))
            self.assertEqual(again["chart"], ch)
            for k in m:
                self.assertAlmostEqual(again["money"][k], m[k], delta=2)
            self.assertEqual((again["company"]["equity"], again["company"]["pays_day"]),
                             (rep["company"]["equity"], rep["company"]["pays_day"]))
        self.assertEqual(self.c.get("/api/flights/..%2f..%2fw").status_code, 404)
        self.assertIsNone(self.c.get("/api/acars/flight").json["flight"])
        self.post("/api/flight/file", code=400)            # can't be filed twice

    def test_board_restart_in_flight(self):
        """The first real flight (2026-12-23): the cloud board restarted and showed a false jump."""
        fid = self.released()
        full = flight(self.ap(self.x["o"]), self.ap(self.x["d"]), air_s=7200)
        live = [x for i, x in enumerate(full) if i % 15 == 0 or any(x[k] != full[i - 1][k] for k in ("og", "pb", "eng"))]
        send = lambda a, b: self.post("/api/acars/live", {"flight": fid, "from": a, "seq": b, "samples": live[a:b]})
        for i in range(0, 300, 10):
            self.assertEqual(send(i, i + 10)["seq"], i + 10)
        db.STATE["co"] = self.co = Company.load(self.dir / "w.json", world=WORLD)
        back = send(300, 310)["seq"]
        self.assertLess(back, 300)                         # it says what it still has …
        self.assertEqual(self.co.flight["seq"], back)      # … and didn't take the part after the gap
        send(back, 310)
        send(305, 320)                                     # overlapping parts are fine
        send(320, len(live))
        tr = self.co.flight["track"]
        self.assertEqual((tr["phase"], tr["flags"]), ("in", []))
        path = self.c.get("/api/flight").json["flight"]["path"]         # the map's track has no hole
        gaps = [T.nm(*a[:2], *b[:2]) for a, b in zip(path, path[1:])]
        self.assertGreater(len(path), 20)
        self.assertLess(max(gaps), 3 * (sum(gaps) / len(gaps)) + 5)
        self.assertAlmostEqual(tr["times"]["on"] - tr["times"]["off"], 7200, delta=15)

    def test_diversion_costs(self):
        self.released()
        af, leg, x = self.co._airframe(), self.co._leg(self.x), self.x
        base = {"block_hours": 1.5, "fuel_kg": 5000}
        a = self.co.e.leg_result(af, leg, x["revenue_usd"], base)
        b = self.co.e.leg_result(af, leg, x["revenue_usd"], dict(base, diverted=True))
        self.assertAlmostEqual(b.revenue, a.revenue * 0.75)
        self.assertAlmostEqual(b.fees - a.fees, 2 * a.hire / 1.5, places=2)

    def test_cancel_costs_nothing(self):
        cash = self.co.e.cash
        self.released()
        self.post("/api/flight/cancel")
        self.assertEqual(self.co.e.cash, cash)
        self.assertIsNotNone(self.co.leg_plan())           # the plan is still good
        self.post("/api/flight/release")

    def test_stopped_flight_can_be_flown_again(self):
        """2026-12-28: MSFS had closed in the descent, ACARS kept calling, and the board said "in the air"."""
        fid = self.released()
        live = flight(self.ap(self.x["o"]), self.ap(self.x["d"]), air_s=7200)[::15]
        now = lambda n, w: self.post("/api/acars/live", {"flight": fid, "from": 0, "seq": n, "samples": [dict(x, w=w) for x in live[:n]]})
        now(200, time.time())
        self.assertIn("in the air", self.post("/api/flight/cancel", code=400)["error"])
        self.assertIn("in the air", self.post("/api/flight/file", {"by_hand": True, "note": "n"}, 400)["error"])
        acars_api.CONTACT["flown"] -= 100                  # no samples for a while, but ACARS is there
        for sim in (0, 1):                                 # MSFS closed, or open in its menu
            self.c.get(f"/api/acars/flight?sim={sim}")
            v = self.c.get("/api/flight").json["flight"]
            self.assertFalse(v["flying"])
            self.assertTrue(v["stopped"]["in_air"])
        cash = self.co.e.cash
        self.co.mission["plan"]["made_at"] -= 90000
        b = self.post("/api/flight/cancel")
        self.assertEqual((self.co.e.cash, self.co.flight, b["mission"]["plan"]), (cash, None, None))   # an old plan is dropped
        fid = self.released()
        now(200, time.time() - 90000)                      # an old flight sent again isn't "in the air"
        self.assertFalse(self.c.get("/api/flight").json["flight"]["flying"])
        now(210, time.time())
        self.post("/api/flight/cancel", {"sure": True})    # and in the air it only needs a yes
        self.assertIsNone(self.co.flight)

    def test_landed_flight_is_filed_unless_it_came_back(self):
        for end, ok in (("d", False), ("o", True)):
            fid = self.released()
            s = flight(self.ap(self.x["o"]), self.ap(self.x[end]), air_s=1800)
            self.c.post(f"/api/acars/recording?flight={fid}", data=T.pack(s))
            r = self.post("/api/flight/cancel", code=200 if ok else 400)
            if not ok:
                self.assertIn("landed", r["error"])
                self.co.cancel_flight()

    def test_the_next_day_starts_by_itself(self):
        e, day = self.co.e, self.co.e.day
        self.released()
        r = self.post("/api/flight/file", {"by_hand": True, "note": "n"})
        rep = self.c.get(f"/api/flights/{r['id']}").json
        self.assertTrue(r["done"])
        self.assertEqual((rep["day"], rep["company"]["pays_day"], e.history[-1]["day"]), (day, day + 3, day))
        c = r["board"]["company"]
        self.assertEqual((c["day"], c["session_open"], r["board"]["mission"]), (day + 1, True, None))
        self.assertEqual(rep["company"]["equity"], e.history[-1]["equity"])       # the day flown, not the new one
        before = e.reputation
        c = self.post("/api/skip")["company"]
        self.assertEqual((c["day"], c["session_open"]), (day + 2, True))
        self.assertAlmostEqual(e.reputation, before - 0.5, delta=0.1)
        again = Company.load(self.dir / "w.json", world=WORLD)                    # and it is saved
        self.assertEqual((again.e.day, again.session_open), (day + 2, True))
        for x in self.c.get("/api/options").json["options"]:
            if x["here"] and x["affordable"]:
                self.post("/api/accept", {"id": x["id"]})
                self.assertEqual(self.post("/api/abandon")["company"]["day"], day + 3)
                break

    def test_a_trip_goes_on_over_days(self):
        self.co.mission["legs"].append(dict(self.x, o=self.x["d"], d=self.x["o"], jobs=[], payload_kg=0, revenue_usd=0.0))
        day = self.co.e.day
        self.released()
        b = self.post("/api/flight/file", {"by_hand": True, "note": "n"})
        self.assertEqual((b["done"], b["board"]["company"]["day"]), (False, day))       # not after the first leg …
        self.assertIn("flown today", self.post("/api/skip", code=400)["error"])
        b = self.post("/api/session/end")                                              # … but the player may go on
        self.assertEqual((b["company"]["day"], b["company"]["session_open"], b["mission"]["next"]), (day + 1, True, 1))

    def test_bankruptcy_stops_the_days(self):
        self.post("/api/abandon")
        self.co.e.cash, self.co.e.receivables = -9e6, []
        self.assertTrue(self.post("/api/skip")["company"]["bankrupt"])
        self.co.session_open = False
        self.co.next_day()
        self.assertFalse(self.co.session_open)

    def test_bad_reports(self):
        self.released()
        for body in ({"block_hours": "x"}, {"block_hours": 99}, {"fuel_kg": -1}, {"payload_kg": 1e9}, {"fuel_kg": "nan"}):
            self.post("/api/flight/file", dict(body, by_hand=True, note="n"), 400)
        self.assertIn("reason", self.post("/api/flight/file", {"by_hand": True}, 400)["error"])
        self.assertIsNotNone(self.co.flight)

    def test_unlikely_fuel_uses_the_plan(self):
        fid = self.released()
        s = flight(self.ap(self.x["o"]), self.ap(self.x["d"]), burn=0.01)
        self.c.post(f"/api/acars/recording?flight={fid}", data=T.pack(s))
        v = self.c.get("/api/flight").json["flight"]
        self.assertEqual(v["start"]["fuel_kg"], 5000)
        self.assertTrue(any("far from the plan" in x for x in v["recorded"]["flags"]))

    def test_flying_rules_add_up_and_are_shown(self):
        self.assertIn(b"/api/rules", self.c.get("/rules").data)
        r = self.c.get("/api/rules").json
        self.assertEqual(sum(p["points"] for p in r["phases"]), 100)
        for p in r["phases"]:
            self.assertEqual(sum(x["points"] for x in p["rules"]), p["points"], p["name"])
            for x in p["rules"]:
                self.assertIn(x["state"], ("ready", "needs"))
                self.assertTrue(all(x[k] for k in ("name", "full", "part", "why", "how")), x["name"])
        for x in (x for g in r["experimental"] for x in g["rules"]):       # collected, never scored
            self.assertNotIn("points", x)
            self.assertIn(x["state"], ("ready", "needs"))
            self.assertTrue(all(x[k] for k in ("name", "limit", "why", "how")), x["name"])
        types = json.loads((ROOT / "data" / "acars_profiles.json").read_text(encoding="utf-8"))["types"]
        brake = next(x for g in r["phases"] for x in g["rules"] if x["name"] == "Braking")
        self.assertEqual(set(brake["n"]["limit_g"]), set(types))                 # a limit for every aircraft
        self.assertEqual([f"{g:.2f} g" for g in brake["n"]["limit_g"].values()], [b[2] for b in r["braking"]["types"]])
        scores = [n for lo, hi, *_ in r["bands"] for n in range(lo, hi + 1)]
        self.assertEqual(sorted(scores), list(range(101)))

    def test_plan_endpoint(self):
        with mock.patch.dict(db._NAVIGRAPH, {"auth": None, "checked": True}):
            self.assertIn("No SimBrief plan, no flight", self.post("/api/flight/plan", {"mode": "generate"}, 400)["error"])
        with mock.patch.dict(db._NAVIGRAPH, {"auth": "auth", "checked": True}), \
                mock.patch("src.integrations.simbrief_client.generate_plan_for") as gen, \
                mock.patch.object(acars_api, "read_plan", side_effect=lambda *_: self.plan()):
            r = self.post("/api/flight/plan", {"mode": "generate"})
            self.assertEqual(gen.call_count, 1)
            self.assertEqual(r["mission"]["plan"]["block_hours"], 1.5)
        with mock.patch.dict(db._NAVIGRAPH, {"auth": "auth", "checked": True}), \
                mock.patch("src.integrations.simbrief_client.generate_plan_for", side_effect=RuntimeError("SimBrief plan/generate error 400: x")):
            r = self.post("/api/flight/plan", {"mode": "generate"}, 400)
            self.assertIn("form_url", r)
            self.assertEqual(db._NAVIGRAPH["auth"], "auth")    # a refused plan isn't a lost login


@unittest.skipUnless(shutil.which("node") and (ROOT / "acars" / "node_modules").exists(), "needs node and npm ci in acars/")
class EndToEnd(Board):
    """The real recorder program against the real board, with the board going away for a while."""
    test_no_plan_no_flight = test_plan_grows_old_before_release = test_less_cargo_needs_a_yes = None
    test_recorded_flight_settles_on_actuals = test_diversion_costs = test_cancel_costs_nothing = None
    test_bad_reports = test_unlikely_fuel_uses_the_plan = test_plan_endpoint = None
    test_board_restart_in_flight = test_stopped_flight_can_be_flown_again = None
    test_landed_flight_is_filed_unless_it_came_back = test_the_next_day_starts_by_itself = None
    test_a_trip_goes_on_over_days = test_bankruptcy_stops_the_days = None

    def test_board_restarts_after_the_simulator_closed(self):
        """Nothing new to send, but the board has forgotten most of the flight: it gets it back."""
        from werkzeug.serving import make_server
        fid, live = self.released(), flight(self.ap(self.x["o"]), self.ap(self.x["d"]), air_s=7200)[:5000:15]
        d = self.dir / "fl" / fid
        d.mkdir(parents=True)
        lines = "\n".join(json.dumps(dict(x, w=1000)) for x in live) + "\n"
        (d / "live.jsonl").write_text(lines, encoding="utf-8")
        (d / "rec.jsonl").write_text(lines, encoding="utf-8")
        (d / "state.json").write_text(json.dumps({"sent": len(live)}), encoding="utf-8")
        (self.dir / "none.jsonl").write_text("", encoding="utf-8")
        srv = make_server("127.0.0.1", 0, db.app, threaded=True)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        node = subprocess.Popen(["node", str(ROOT / "acars" / "recorder.js"), "--board", f"http://127.0.0.1:{srv.server_port}", "--dir",
                                 str(self.dir / "fl"), "--replay", str(self.dir / "none.jsonl"), "--pipe",
                                 f"nwc-test-{srv.server_port}"], stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        try:
            self.wait(lambda: self.co.flight["seq"] == len(live))
            v = self.c.get("/api/flight").json["flight"]
            self.assertEqual((v["phase"], v["flying"], v["live"]["fuel_kg"]), ("off", False, round(live[-1]["fuel"])))
            self.post("/api/flight/cancel")
        finally:
            node.kill()
            node.wait()
            srv.shutdown()
            srv.server_close()

    def test_recorder(self):
        from werkzeug.serving import make_server
        rec = self.dir / "in.jsonl"
        samples = flight(self.ap(self.x["o"]), self.ap(self.x["d"]), air_s=3600, frames=True)
        samples.sort(key=lambda x: x["t"])
        rec.write_text("\n".join(map(json.dumps, samples)), encoding="utf-8")
        srv = make_server("127.0.0.1", 0, db.app, threaded=True)
        port = srv.server_port
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        node = subprocess.Popen(["node", str(ROOT / "acars" / "recorder.js"), "--board", f"http://127.0.0.1:{port}", "--dir",
                                 str(self.dir / "fl"), "--replay", str(rec), "--speed", "500", "--pipe", f"nwc-test-{port}"],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
        try:
            time.sleep(1.5)
            fid = self.released()
            self.wait(lambda: self.co.flight["track"]["phase"] == "off")
            saved = self.co.flight["seq"]
            self.wait(lambda: self.co.flight["seq"] > saved + 3)       # well past the last save
            srv.shutdown()
            srv.server_close()                             # the internet goes away in flight …
            time.sleep(2)
            db.STATE["co"] = self.co = Company.load(self.dir / "w.json", world=WORLD)      # … the board restarts …
            before = self.co.flight["seq"]
            srv = make_server("127.0.0.1", port, db.app, threaded=True)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            self.wait(lambda: self.co.flight["final"])     # … and everything arrives afterwards
            self.assertGreater(self.co.flight["seq"], before)
            r = self.c.get("/api/flight").json
            self.assertEqual(r["acars"]["state"], "recording")
            v = r["flight"]
            self.assertAlmostEqual(v["recorded"]["block_hours"], 4200 / 3600, delta=0.02)
            self.assertAlmostEqual(v["recorded"]["fuel_kg"], 4200, delta=25)
            self.assertEqual((v["recorded"]["landing"]["g"], v["recorded"]["flags"]), (1.42, []))
            self.post("/api/flight/file")
            self.assertTrue((self.dir / "flights" / fid / "report.json").exists())
            self.wait(lambda: "closed" in (self.dir / "fl" / "acars.log").read_text(encoding="utf-8"))
        finally:
            node.kill()
            out = node.communicate()[0]
            srv.shutdown()
            srv.server_close()
        self.assertIn("still being saved", out)
        self.assertIn("sending it the missing part", out)
        self.assertNotIn("NO RELEASED FLIGHT", out)

    def test_flown_while_the_board_is_unreachable(self):
        """Released, but the recorder can't reach the board until after landing: nothing is lost."""
        from werkzeug.serving import make_server
        samples = sorted(flight(self.ap(self.x["o"]), self.ap(self.x["d"]), air_s=3600, frames=True), key=lambda x: x["t"])
        samples += [dict(samples[-1], t=samples[-1]["t"] + i) for i in range(1, 90)]
        (self.dir / "in.jsonl").write_text("\n".join(map(json.dumps, samples)), encoding="utf-8")
        srv = make_server("127.0.0.1", 0, db.app, threaded=True)
        port = srv.server_port
        srv.server_close()
        fid = self.released()
        node = subprocess.Popen(["node", str(ROOT / "acars" / "recorder.js"), "--board", f"http://127.0.0.1:{port}", "--dir",
                                 str(self.dir / "fl"), "--replay", str(self.dir / "in.jsonl"), "--speed", "1500", "--now", "--pipe",
                                 f"nwc-test-{port}"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
        log = self.dir / "fl" / "acars.log"
        srv = None
        try:
            self.wait(lambda: log.exists() and "belongs to no leg" in log.read_text(encoding="utf-8"))
            self.assertEqual(self.co.flight["seq"], -1)
            srv = make_server("127.0.0.1", port, db.app, threaded=True)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            self.wait(lambda: self.co.flight["final"])
            v = self.c.get("/api/flight").json["flight"]
            self.assertAlmostEqual(v["recorded"]["block_hours"], 4200 / 3600, delta=0.02)
            self.assertAlmostEqual(v["recorded"]["fuel_kg"], 4200, delta=25)
            self.assertEqual((v["recorded"]["landing"]["g"], v["recorded"]["flags"]), (1.42, []))
            self.assertEqual([p.name for p in (self.dir / "fl").iterdir() if p.is_dir()], [fid])
        finally:
            node.kill()
            out = node.communicate()[0]
            if srv:
                srv.shutdown()
                srv.server_close()
        self.assertIn("NO RELEASED FLIGHT", out)
        self.assertIn("is the board running", out)

    def test_flown_before_the_release_does_not_count(self):
        from werkzeug.serving import make_server
        (self.dir / "in.jsonl").write_text("\n".join(json.dumps(x) for x in flight(self.ap(self.x["o"]), self.ap(self.x["d"]))), encoding="utf-8")
        srv = make_server("127.0.0.1", 0, db.app, threaded=True)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        node = subprocess.Popen(["node", str(ROOT / "acars" / "recorder.js"), "--board", f"http://127.0.0.1:{srv.server_port}", "--dir",
                                 str(self.dir / "fl"), "--replay", str(self.dir / "in.jsonl"), "--speed", "3000", "--now", "--pipe",
                                 f"nwc-test-{srv.server_port}"], stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        try:
            self.wait(lambda: list((self.dir / "fl").glob("UNASSIGNED-*/rec.jsonl")))
            time.sleep(3)                                  # the replay is over
            self.released()
            log = self.dir / "fl" / "acars.log"
            self.wait(lambda: "released: recording" in log.read_text(encoding="utf-8"))
            time.sleep(1)
            self.assertEqual((self.co.flight["track"]["phase"], self.co.flight["seq"]), ("waiting", -1))
            self.assertTrue(list((self.dir / "fl").glob("UNASSIGNED-*/rec.jsonl")))    # and it isn't deleted
        finally:
            node.kill()
            node.wait()
            srv.shutdown()
            srv.server_close()

    def wait(self, ok, s=25):
        end = time.time() + s
        while not ok():
            self.assertLess(time.time(), end, "timed out")
            time.sleep(0.1)


class ShortTrips(unittest.TestCase):
    """The user's decision of 2026-12-30: a full 737 earns money on a short trip."""

    def test_full_737_with_the_cheapest_common_cargo_pays(self):
        from src.economy.engine import Economy, Leg, Mission, World, load_params
        from src.tools.flight_calculator import calculate_revenue
        w = World()
        e = Economy(load_params(), w, 1)
        af = next(a for a in e.airframes if a.code == "B738F")
        for o, d in (("KLAS", "KSFO"), ("KBOS", "KJFK"), ("LIRF", "LDZA"), ("EKCH", "EDDP")):
            af.location, af.available_day = o, 0
            kg = w.capacity("B738F", o, d, e.today)[0]
            usd = calculate_revenue(kg, w.nm(o, d), "general_freight", 50,
                                    origin_country=w.airports[o]["country_code"],
                                    dest_country=w.airports[d]["country_code"])
            leg = Leg(o, d, [{"job_id": "1", "cargo_type": "general_freight", "weight_kg": kg,
                              "volume_m3": kg / 200, "revenue_usd": usd}], kg, usd)
            self.assertGreater(e.evaluate(Mission(af, [leg])).profit, 0, f"{o}-{d}")

    def test_price_rises_with_distance(self):
        from src.tools.flight_calculator import _tiered_yield
        for a, b in (("US", "US"), ("DE", "FR"), ("CN", "JP"), ("NZ", "AU"), ("CO", "EC")):
            y = [_tiered_yield(a, b, km) for km in range(200, 5000, 100)]
            self.assertEqual(y, sorted(y))


class AirportSize(unittest.TestCase):
    """An airport's real yearly tonnage decides how often it has cargo and how much."""

    def test_bigger_airports_get_more_cargo(self):
        from src.economy.engine import Economy, World, load_params
        w = World()
        e = Economy(load_params(), w, 1)
        rate = e.batches_per_day
        self.assertAlmostEqual(rate("ZSPD") / rate("KDFW"), (3778 / 750) ** 0.5)
        self.assertEqual(rate("EDDK"), rate("KDFW"))              # same tonnage, different number of routes
        self.assertGreater(rate("LEBB"), 0)                       # small airports aren't forgotten
        before, e.reputation = rate("ZSPD"), 80
        self.assertGreater(rate("ZSPD"), before)                  # a better name still brings more work
        days, kg = {}, {}
        for seed in range(4):
            e = Economy(load_params(), w, seed)
            for _ in range(60):
                e.start_day()
                for o in ("VHHH", "ZSPD", "OMDB", "LFLL", "LDZA", "LPPR"):
                    now = sum(j["weight_kg"] for d in w.routes_from[o] for j in e.jobs.get((o, d), []))
                    days[o], kg[o] = days.get(o, 0) + (now > 0), kg.get(o, 0) + now
        self.assertGreater(min(days[o] for o in ("VHHH", "ZSPD", "OMDB")), 1.7 * max(days[o] for o in ("LFLL", "LDZA", "LPPR")))
        self.assertGreater(min(kg[o] for o in ("VHHH", "ZSPD", "OMDB")), 5 * max(kg[o] for o in ("LFLL", "LDZA", "LPPR")))


class Splitting(unittest.TestCase):
    """Shipments spread over several flights (economy.json market.split)."""

    def setUp(self):
        from src.economy.engine import Economy, World, load_params
        self.e = Economy(load_params(), World(), 3)
        self.e.start_day()
        self.af = next(a for a in self.e.airframes if a.code == "B738F")
        self.af.location, self.af.available_day = "EDDP", 0
        self.cap = self.e.w.capacity("B738F", "EDDP", "LIRF", self.e.today)[0]

    def offer(self, *jobs):
        self.e.jobs[("EDDP", "LIRF")] = [
            {"job_id": str(i), "cargo_type": t, "weight_kg": kg, "volume_m3": kg / 200, "revenue_usd": usd,
             "rate_jitter": x, "expire_day": self.e.day + 1} for i, (t, kg, usd, x) in enumerate(jobs)]

    def fill(self, taken=()):
        return self.e.fill_leg("B738F", "EDDP", "LIRF", taken)

    def market(self):
        return self.e.jobs[("EDDP", "LIRF")]

    def test_fills_the_aircraft_and_leaves_the_rest(self):
        from src.economy.engine import remove_jobs
        self.offer(("general_freight", 15000, 15000, 1), ("general_freight", 12000, 13000, 1))
        leg = self.fill()
        self.assertAlmostEqual(leg.payload_kg, self.cap, delta=1)
        left = remove_jobs(self.market(), leg.jobs)
        self.assertAlmostEqual(leg.payload_kg + sum(j["weight_kg"] for j in left), 27000, places=3)
        self.assertAlmostEqual(leg.revenue + sum(j["revenue_usd"] for j in left), 28000, places=3)
        again = self.fill(leg.jobs)                # a later leg of the same trip gets the rest
        self.assertAlmostEqual(again.payload_kg, 27000 - leg.payload_kg, places=3)

    def test_outsize_travels_whole(self):
        self.offer(("outsize_heavy", 30000, 90000, 1))
        self.assertEqual(self.fill().payload_kg, 0)

    def test_rush_premium_only_when_not_split(self):
        self.offer(("automotive_parts", 36000, 108000, 3))
        leg = self.fill()
        self.assertAlmostEqual(leg.revenue / leg.payload_kg, 1.0)
        self.offer(("automotive_parts", 20000, 60000, 3), ("general_freight", 20000, 20000, 1))
        leg = self.fill()
        self.assertAlmostEqual(leg.revenue, 60000 + (leg.payload_kg - 20000), delta=1)

    def test_no_crumbs(self):
        self.offer(("general_freight", self.cap + 200, 30000, 1))
        self.assertGreaterEqual(self.cap + 200 - self.fill().payload_kg, 1000)

    def test_never_worse_than_whole_shipments(self):
        import random
        from src.economy.engine import _best_load, _best_whole
        r, split = random.Random(1), self.e.p["market"]["split"]
        for _ in range(200):
            self.offer(*[(r.choice(["general_freight", "outsize_heavy", "automotive_parts"]), kg, kg * r.uniform(.5, 5),
                          r.choice([1, 1, 2.5])) for kg in (r.uniform(500, 40000) for _ in range(r.randint(1, 7)))])
            new = _best_load(self.market(), self.cap, split)
            self.assertLessEqual(sum(j["weight_kg"] for j in new), self.cap + 0.01)
            self.assertGreaterEqual(sum(j["revenue_usd"] for j in new) + 0.02,
                                    sum(j["revenue_usd"] for j in _best_whole(self.market(), self.cap)))

    def test_accept_save_abandon(self):
        import tempfile
        from src.economy.dispatch import custom_mission
        from src.economy.state import Company
        self.offer(("general_freight", 15000, 30000, 1), ("general_freight", 12000, 13000, 1))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.json"
            co = Company(self.e, True, path)
            m, d, err = custom_mission(self.e, self.af.name, ["LIRF"])
            self.assertEqual(err, "")
            self.assertIn("6.9 t left behind: the aircraft is full (max 20.1 t", d["legs"][0]["note"])
            co.accept(m)
            self.assertAlmostEqual(sum(j["weight_kg"] for j in self.market()), 27000 - m.legs[0].payload_kg, places=3)
            co = Company.load(path)                # the saved company keeps the pieces
            co.abandon()
            jobs = co.e.jobs[("EDDP", "LIRF")]
            self.assertEqual(len(jobs), 2)         # joined again, not duplicated
            self.assertAlmostEqual(sum(j["weight_kg"] for j in jobs), 27000, places=3)
            self.assertAlmostEqual(sum(j["revenue_usd"] for j in jobs), 43000, places=3)

    def test_never_more_than_the_aircraft_can_load(self):
        """The simulator's 737 takes 20,096 kg, less than its weights allow; other limits still count."""
        from src.tools.payload_range import payload_limit
        spec = self.e.w.spec_by_code["B738F"]
        self.assertEqual(payload_limit(spec, 100), (20096, "structural"))
        for code in ("B772F", "MD11F", "RJ1HQT"):
            other = self.e.w.spec_by_code[code]
            self.assertEqual(other["max_cargo_weight_kg"], other["mzfw_kg"] - other["oew_kg"])
        self.assertEqual(payload_limit(spec, 100, ldw_limit_kg=55000)[1], "airport_landing")
        self.assertLess(payload_limit(spec, 3500)[0], 20096)

    def offer_volume(self, *jobs):
        self.offer(*[(t, kg, usd, x) for t, kg, _, usd, x in jobs])
        for j, (_, _, m3, _, _) in zip(self.market(), jobs):
            j["volume_m3"] = m3

    def test_light_cargo_fills_the_hold_first(self):
        from src.economy.dispatch import custom_mission
        from src.economy.engine import volume
        self.offer_volume(("ecommerce", 20000, 200, 40000, 1))         # 100 kg/m³ in a 185 m³ hold
        m, d, err = custom_mission(self.e, self.af.name, ["LIRF"])
        leg, x = m.legs[0], d["legs"][0]
        self.assertEqual(err, "")
        self.assertAlmostEqual(leg.payload_kg, 18500, delta=5)
        self.assertLessEqual(volume(leg.jobs), 185.01)
        self.assertEqual((x["volume_m3"], x["hold_m3"], x["note_kind"]), (185, 185, "hold"))
        self.assertIn("1.5 t left behind: the hold is full (185 of 185 m³)", x["note"])

    def test_dense_and_light_cargo_are_mixed(self):
        """Parcels alone fill the hold, parts alone reach the weight limit; together they use both."""
        self.offer_volume(("ecommerce", 18000, 180, 36000, 1), ("automotive_parts", 18000, 36, 27000, 1))
        leg = self.fill()
        self.assertEqual({j["cargo_type"] for j in leg.jobs}, {"ecommerce", "automotive_parts"})
        self.assertGreater(leg.payload_kg, 19900)
        self.assertGreater(leg.revenue, 38500)                       # more than either could earn alone

    def test_bulky_whole_shipment_stays_behind(self):
        self.offer_volume(("outsize_heavy", 15000, 190, 90000, 1))
        self.assertEqual(self.fill().payload_kg, 0)

    def test_no_flight_exceeds_either_limit(self):
        from src.economy.engine import Economy, volume
        full = 0
        for seed in range(3):
            e = Economy(self.e.p, self.e.w, seed)
            for _ in range(25):
                e.start_day()
                for o, d in list(e.jobs):
                    for code in ("B772F", "MD11F", "B738F", "RJ1HQT"):
                        if e.w.allowed(code, o, d):
                            leg, cap = e.fill_leg(code, o, d), e.w.capacity(code, o, d, e.today)[0]
                            self.assertLessEqual(leg.payload_kg, cap + 0.01)
                            self.assertLessEqual(volume(leg.jobs), e.w.hold(code) + 0.01)
                            full += volume(leg.jobs) > 0.98 * e.w.hold(code) and leg.payload_kg < 0.95 * cap
        self.assertGreater(full, 20)                                  # the hold often fills first

    def test_same_route_twice_in_one_trip(self):
        from src.economy.dispatch import custom_mission
        self.offer(("general_freight", 15000, 30000, 1), ("general_freight", 12000, 13000, 1))
        m, d, err = custom_mission(self.e, self.af.name, ["LIRF", "EDDP", "LIRF"])
        self.assertEqual(err, "")
        first, last = d["legs"][0], d["legs"][2]
        self.assertEqual(first["left_kg"], last["payload_kg"])
        self.assertEqual((last["left_kg"], last["note_kind"]), (0, "all"))

    def test_pieces_count_once(self):
        from src.economy.engine import job_share, split_job
        a, b = split_job({"job_id": "1", "weight_kg": 10000, "revenue_usd": 1}, 4000)
        self.assertAlmostEqual(job_share(a) + job_share(b), 1)
        c, d = split_job(b, 2000)
        self.assertAlmostEqual(job_share(a) + job_share(c) + job_share(d), 1)


if __name__ == "__main__":
    unittest.main()
