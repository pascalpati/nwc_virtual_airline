"""Save and load the company state (todo 13.2, docs/economy_design.md).

The whole Economy is written to one JSON file so a session started today
continues next week exactly where it stopped: cash, money owed by
customers, reputation, market and fuel indices, every pool aircraft's
position and hours, open cargo and charters, the ledger and the history.
Both random-number streams are saved too, so a reloaded company behaves
exactly as one that was never closed.

    from src.economy.state import Company
    co = Company.load_or_new()          # data/company/nwc_company.json
    co.start_session(); ...; co.save()
"""
from __future__ import annotations

import json
import os
import random
import time
from datetime import date
from pathlib import Path
from typing import Optional

from src.economy.engine import ROOT, Economy, Leg, Mission, Result, World, load_params

SAVE_DIR = ROOT / "data" / "company"
SAVE_FILE = SAVE_DIR / "nwc_company.json"
FORMAT_VERSION = 1


def _rng_state_to_json(state: tuple) -> list:
    version, internal, gauss_next = state
    return [version, list(internal), gauss_next]


def _rng_state_from_json(data: list) -> tuple:
    version, internal, gauss_next = data
    return (version, tuple(internal), gauss_next)


def to_dict(e: Economy, session_open: bool) -> dict:
    return {
        "format_version": FORMAT_VERSION,
        "seed": e.seed,
        "start": e.start.isoformat(),
        "day": e.day,
        "session_open": session_open,
        "cash": e.cash,
        "receivables": [list(r) for r in e.receivables],
        "reputation": e.reputation,
        "share_base": e.share_base,
        "market": e.market,
        "fuel_index": e.fuel_index,
        "jobs": [{"o": o, "d": d, "jobs": js} for (o, d), js in e.jobs.items() if js],
        "charters": e.charters,
        "bankrupt_day": e.bankrupt_day,
        "airframes": [{"name": a.name, "code": a.code, "location": a.location,
                       "bh_since_check": a.bh_since_check, "available_day": a.available_day}
                      for a in e.airframes],
        "ledger": e.ledger,
        "history": e.history,
        "totals": e.totals,
        "counts": e.counts,
        "rng_state": _rng_state_to_json(e.rng.getstate()),
        "global_rng_state": _rng_state_to_json(random.getstate()),
    }


def from_dict(data: dict, params: dict, world: World) -> tuple[Economy, bool]:
    if data.get("format_version") != FORMAT_VERSION:
        raise ValueError(f"unsupported save format {data.get('format_version')}")
    e = Economy(params, world, seed=data["seed"], start=date.fromisoformat(data["start"]), warm_up=False)
    e.day = data["day"]
    e.cash = data["cash"]
    # shorter payment terms also count for money already owed
    latest = e.day + params["company"]["receivable_days"]
    e.receivables = [(min(due, latest), gross, comm) for due, gross, comm in data["receivables"]]
    e.reputation = data["reputation"]
    e.share_base = float(data.get("share_base", params["market"]["share_base"]))
    e.market = data["market"]
    e.fuel_index = data["fuel_index"]
    e.jobs = {(x["o"], x["d"]): x["jobs"] for x in data["jobs"]}
    e.charters = [dict(ch, legs=[tuple(l) for l in ch["legs"]]) for ch in data["charters"]]
    e.bankrupt_day = data["bankrupt_day"]
    saved = {a["name"]: a for a in data["airframes"]}
    for af in e.airframes:                       # fleet.json may have changed since the save
        s = saved.get(af.name)
        if s:
            af.location = s["location"]
            af.bh_since_check = s["bh_since_check"]
            af.available_day = s["available_day"]
    e.ledger = data["ledger"]
    e.history = data["history"]
    e.totals.update(data["totals"])
    e.counts.update(data["counts"])
    e.rng.setstate(_rng_state_from_json(data["rng_state"]))
    random.setstate(_rng_state_from_json(data["global_rng_state"]))
    return e, data["session_open"]


def previous_backup(path: Path) -> Path:
    """The save before the last action (rolling, rewritten on every save)."""
    return path.with_suffix(".bak")


def replaced_backup(path: Path) -> Path:
    """The company a new company replaced (one slot: the next replacement overwrites it)."""
    return path.with_suffix(".replaced.bak")


class Company:
    """The saved company plus the session flow the dispatch board drives.

    A session is one company day: `start_session` opens it (customers pay,
    overhead, new cargo and charters), then `fly` or `skip` closes it.
    Every change is saved straight away.

    The dispatch board flies a mission leg by leg instead, over as many
    sessions as the player needs: `accept` hires the aircraft and freezes the
    cargo (off the market, price locked, no expiry); each `fly_leg` settles
    one leg; the session closes with `end_session`, or by itself after the
    last leg. Between sessions the aircraft waits where it landed, at no
    cost. `abandon` gives up the rest: unflown cargo goes back to the market
    and reputation drops as for a skipped session.
    """

    def __init__(self, economy: Economy, session_open: bool = False, path: Path = SAVE_FILE,
                 mission: Optional[dict] = None, flights: Optional[list] = None):
        self.e = economy
        self.session_open = session_open
        self.path = path
        self.mission = mission                  # the accepted mission being flown, or None
        self.minimum_hire = 0.0                 # hire top-up charged with the last leg settled
        self.flights = flights or []            # filed flight reports, short form, oldest first

    # -- persistence -----------------------------------------------------------
    @classmethod
    def new(cls, seed: int = 0, start: date = date(2027, 1, 4), path: Path = SAVE_FILE,
            params: Optional[dict] = None, world: Optional[World] = None,
            difficulty: str = "normal") -> "Company":
        """A new company. difficulty sets NWC's market share (economy.json market.difficulty)."""
        params = params or load_params()
        levels = params["market"].get("difficulty", {})
        if difficulty not in levels:
            raise ValueError(f"difficulty must be one of {', '.join(levels)}")
        co = cls(Economy(params, world or World(), seed=seed, start=start,
                         share_base=levels[difficulty]), False, path)
        if path.exists():                       # replacing a company: keep it, once
            os.replace(path, replaced_backup(path))
            previous_backup(path).unlink(missing_ok=True)   # belonged to the old company
        co.save()
        return co

    @classmethod
    def load(cls, path: Path = SAVE_FILE, params: Optional[dict] = None,
             world: Optional[World] = None) -> "Company":
        data = json.loads(path.read_text(encoding="utf-8"))
        e, open_ = from_dict(data, params or load_params(), world or World())
        if e.day == 0 and not open_ and not any(e.jobs.values()):
            e.warm_up_market()                  # a save made before the warm-up existed
        return cls(e, open_, path, data.get("mission"), data.get("flights"))

    @classmethod
    def load_or_new(cls, path: Path = SAVE_FILE, seed: int = 0, world: Optional[World] = None) -> "Company":
        return cls.load(path, world=world) if path.exists() else cls.new(seed=seed, path=path, world=world)

    def save(self) -> None:
        """Write atomically and keep the previous save as .bak (so a company has
        at most two backups: .bak, and .replaced.bak from Company.new)."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(to_dict(self.e, self.session_open), mission=self.mission,
                                       flights=self.flights[-200:]), indent=1), encoding="utf-8")
        if self.path.exists():
            os.replace(self.path, previous_backup(self.path))
        os.replace(tmp, self.path)

    # -- session flow ------------------------------------------------------------
    @property
    def bankrupt(self) -> bool:
        return self.e.bankrupt_day is not None

    def start_session(self) -> None:
        if self.session_open:
            raise RuntimeError("a session is already open")
        if self.bankrupt:
            raise RuntimeError("the company is bankrupt")
        self.e.start_day()
        self.session_open = True
        self.save()

    def next_day(self) -> None:
        """The board always has a day open: once one is over, the next begins."""
        if not self.session_open and not self.bankrupt:
            self.start_session()

    def fly(self, m: Mission) -> Result:
        """Settle a mission with the estimated block hours and fuel (actuals: todo 13.4/14)."""
        if not self.session_open:
            raise RuntimeError("start a session first")
        res = self.e.evaluate(m)
        if res is None:
            raise ValueError("mission breaks a physical or session limit")
        if not self.e.affordable(res):
            raise ValueError("not enough cash and credit for the hire and costs")
        self.e.fly(m)
        self.e.end_day(res, m)
        self.session_open = False
        self.save()
        return res

    def skip(self) -> None:
        if not self.session_open:
            raise RuntimeError("no open session")
        self._not_released()
        if self.mission and self.mission["session"]["legs"]:
            raise RuntimeError("legs were flown today: go on to the next day instead")
        self.e.end_day(None, None)
        self.session_open = False
        self.save()

    # -- missions flown leg by leg -------------------------------------------------
    def _airframe(self):
        return next(a for a in self.e.airframes if a.name == self.mission["airframe"])

    @staticmethod
    def _leg(x: dict) -> Leg:
        return Leg(x["o"], x["d"], x["jobs"], x["payload_kg"], 0.0)

    def accept(self, m: Mission) -> Result:
        """Hire the aircraft for the mission and freeze its cargo."""
        if not self.session_open:
            raise RuntimeError("start a session first")
        if self.mission:
            raise RuntimeError("finish or abandon the mission you have accepted first")
        if m.legs[0].o != m.airframe.location:
            raise ValueError(f"no aircraft at {m.legs[0].o}: bring one there first")
        res = self.e.evaluate(m, per_leg_cap=True)
        if res is None:
            raise ValueError("mission breaks a physical or session limit")
        if not self.e.affordable(res):
            raise ValueError("not enough cash and credit for the hire and costs")
        e, legs = self.e, []
        for i, leg in enumerate(m.legs):
            ids = {j["job_id"] for j in leg.jobs}
            if ids:                                # off the market: nobody else takes it
                e.jobs[(leg.o, leg.d)] = [j for j in e.jobs.get((leg.o, leg.d), []) if j["job_id"] not in ids]
            revenue = (m.charter["price"] if i == len(m.legs) - 1 else 0.0) if m.charter else leg.revenue * e.market
            legs.append({"o": leg.o, "d": leg.d, "jobs": leg.jobs, "payload_kg": leg.payload_kg,
                         "revenue_usd": revenue, "flown_day": None, "profit": None})
        if m.charter:
            e.charters.remove(m.charter)
        self.mission = {"airframe": m.airframe.name, "accepted_day": e.day, "legs": legs,
                        "charter": m.charter, "estimate": {"profit": round(res.profit), "block_hours": res.block_hours},
                        "block_hours": 0.0, "session": {"day": e.day, "legs": [], "block_hours": 0.0}}
        self.save()
        return res

    def next_leg(self) -> Optional[int]:
        if not self.mission:
            return None
        return next((i for i, x in enumerate(self.mission["legs"]) if x["flown_day"] is None), None)

    def _session(self) -> dict:
        s = self.mission["session"]
        if s["day"] != self.e.day:                 # a new session since the last leg
            s.update(day=self.e.day, legs=[], block_hours=0.0)
        return s

    def leg_plan(self) -> Optional[dict]:
        """The SimBrief plan read back for the next leg, if any."""
        p = (self.mission or {}).get("plan")
        return p if p and p["leg"] == self.next_leg() else None

    def leg_check(self) -> tuple[Optional[Result], str]:
        """(money for the next leg, "" or why it can't be flown now), on SimBrief's
        block time and fuel once there is a plan, on the board's estimates before."""
        i = self.next_leg()
        if i is None:
            return None, "no accepted mission"
        x, af = self.mission["legs"][i], self._airframe()
        p = self.leg_plan()
        res = self.e.leg_result(af, self._leg(x), x["revenue_usd"], p and {
            "block_hours": p["block_hours"], "fuel_kg": p["fuel_kg"], "payload_kg": p["carried_kg"]})
        if not self.session_open:
            return res, "start a session first"
        s, cap = self._session(), self.e.p["session"]["max_block_hours"]
        if s["legs"] and s["block_hours"] + res.block_hours > cap:
            return res, (f"today already has {s['block_hours']:.1f} h; with {res.block_hours:.1f} h more "
                         f"it would pass {cap:g} h: press \"Next day\" to go on")
        if not self.e.affordable(res):
            return res, "not enough cash and credit for this leg's costs"
        return res, ""

    # -- plan, release, file (docs/acars_design.md) ----------------------------------
    @property
    def flight(self) -> Optional[dict]:
        """The released flight, or None."""
        return (self.mission or {}).get("flight")

    def _not_released(self) -> None:
        if self.flight:
            raise RuntimeError("a flight is released: file its report or cancel the release first")

    def set_plan(self, plan: dict, now: Optional[float] = None) -> str:
        """Keep the SimBrief plan for the next leg. Returns "" or why it can't be used
        (then nothing is kept)."""
        from src.acars.plan import check_plan
        i = self.next_leg()
        if i is None:
            raise RuntimeError("no accepted mission")
        self._not_released()
        x = self.mission["legs"][i]
        why, short = check_plan(plan, x["o"], x["d"], self._airframe().spec.get("simbrief_profile_id"),
                                x["payload_kg"], now or time.time(), self.e.p["acars"]["plan_max_age_hours"])
        self.mission["plan"] = None if why else dict(plan, leg=i, short_kg=short, carried_kg=x["payload_kg"] - short)
        self.save()
        return why

    def release(self, leave_behind: bool = False, now: Optional[float] = None) -> dict:
        """Release the next leg for flight. No SimBrief plan, no flight."""
        self._not_released()
        res, why = self.leg_check()
        if res is None or why:
            raise RuntimeError(why)
        p, now = self.leg_plan(), now or time.time()
        if not p:
            raise RuntimeError("no SimBrief plan for this leg: plan it first")
        why = self.set_plan(p, now)                # it may have grown too old
        if why:
            raise RuntimeError(why)
        p = self.leg_plan()
        if p["short_kg"] and not leave_behind:
            raise ValueError(f"SimBrief carries {p['short_kg'] / 1000:.1f} t less than this leg's cargo: "
                             "confirm leaving it behind, unpaid")
        from src.acars.tracker import new_state
        x, ap = self.mission["legs"][p["leg"]], self.e.w.airports
        self.mission["flight"] = {
            "id": time.strftime("%Y%m%d-%H%M%S", time.gmtime(now)) + f"-{x['o']}-{x['d']}",
            "leg": p["leg"], "o": x["o"], "d": x["d"], "airframe": self.mission["airframe"],
            "code": self._airframe().code, "released_at": now, "plan": p, "seq": -1, "final": False,
            "track": new_state([ap[x["o"]]["lat"], ap[x["o"]]["lon"]], [ap[x["d"]]["lat"], ap[x["d"]]["lon"]])}
        self.save()
        return self.mission["flight"]

    def cancel_flight(self) -> None:
        """Take the release back: nothing is charged and the leg can be flown again."""
        if not self.flight:
            raise RuntimeError("no released flight")
        self.mission["flight"] = None
        p = self.mission.get("plan")
        if p and time.time() - p["made_at"] > self.e.p["acars"]["plan_max_age_hours"] * 3600:
            self.mission["plan"] = None            # too old to release again: ask for a new one
        self.save()

    def file_flight(self, actual: dict) -> tuple[Result, bool]:
        """Settle the released flight on its report. It has happened, so hours and
        credit don't block it."""
        if not self.flight:
            raise RuntimeError("no released flight")
        self.mission["flight"] = None
        return self._settle(actual)

    def fly_leg(self) -> tuple[Result, bool]:
        """Settle the next leg with estimates, without a flight (simulations and tests;
        the board releases and files flights). Returns (result, mission finished)."""
        self._not_released()
        res, why = self.leg_check()
        if why:
            raise (RuntimeError if res is None or not self.session_open else ValueError)(why)
        return self._settle(None)

    def _settle(self, actual: Optional[dict]) -> tuple[Result, bool]:
        """Book the next leg. The session closes after the mission's last leg."""
        i, ms, af = self.next_leg(), self.mission, self._airframe()
        x, last = ms["legs"][i], i == len(ms["legs"]) - 1
        res = self.e.fly_leg(af, self._leg(x), x["revenue_usd"], charter_done=bool(ms["charter"]) and last,
                             actual=actual)
        ms["plan"] = None
        self.minimum_hire = 0.0
        ms["block_hours"] += res.block_hours
        s = self._session()
        s["legs"].append(i)
        s["block_hours"] += res.block_hours
        if last:
            self.minimum_hire = self.e.finish_mission(af, ms["block_hours"])
        x["flown_day"], x["profit"] = self.e.day, round(res.profit - self.minimum_hire)
        if last:
            self._close_session()
            self.mission = None
        self.save()
        return res, last

    def _close_session(self) -> None:
        """End the open session with the legs flown in it (history and reputation)."""
        ms, s = self.mission, self.mission["session"]
        if not s["legs"] or s["day"] != self.e.day:
            self.e.end_day(None, None)
        else:
            af = self._airframe()
            legs = [ms["legs"][i] for i in s["legs"]]
            # history records the session's profit: the legs' profits as revenue, no costs
            res = Result(sum(x["profit"] for x in legs), 0, 0, 0, 0, 0, s["block_hours"], 0, 0, 0)
            self.e.end_day(res, Mission(af, [self._leg(x) for x in legs], charter=ms["charter"]))
        self.session_open = False

    def end_session(self) -> None:
        """Close a session after flying some of the mission's legs; the aircraft waits."""
        if not self.session_open:
            raise RuntimeError("no open session")
        self._not_released()
        if not self.mission or not self._session()["legs"]:
            raise RuntimeError("no leg flown today: fly one, or skip the day")
        self._close_session()
        self.save()

    def abandon(self) -> None:
        """Give up the rest of the mission. Delivered cargo is still paid; the rest
        goes back to the market. Closes an open session."""
        if not self.mission:
            raise RuntimeError("no accepted mission")
        self._not_released()
        e, ms, af = self.e, self.mission, self._airframe()
        for x in ms["legs"]:
            if x["flown_day"] is None:
                for j in x["jobs"]:
                    e.jobs.setdefault((x["o"], x["d"]), []).append(dict(j, expire_day=max(j["expire_day"], e.day)))
        if ms["block_hours"]:
            e.finish_mission(af, ms["block_hours"])
        e.reputation += e.p["reputation"]["per_empty_session"]
        if self.session_open:
            flown_now = self._session()["legs"]
            self._close_session()
            if not flown_now:                       # _close_session already charged the empty session
                e.reputation -= e.p["reputation"]["per_empty_session"]
        self.mission = None
        self.save()
