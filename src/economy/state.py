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
from datetime import date
from pathlib import Path
from typing import Optional

from src.economy.engine import ROOT, Economy, Mission, Result, World, load_params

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
    e.receivables = [tuple(r) for r in data["receivables"]]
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
    overhead, new cargo and charters), then exactly one of `fly` or `skip`
    closes it. Every change is saved straight away.
    """

    def __init__(self, economy: Economy, session_open: bool = False, path: Path = SAVE_FILE):
        self.e = economy
        self.session_open = session_open
        self.path = path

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
        return cls(e, open_, path)

    @classmethod
    def load_or_new(cls, path: Path = SAVE_FILE, seed: int = 0, world: Optional[World] = None) -> "Company":
        return cls.load(path, world=world) if path.exists() else cls.new(seed=seed, path=path, world=world)

    def save(self) -> None:
        """Write atomically and keep the previous save as .bak (so a company has
        at most two backups: .bak, and .replaced.bak from Company.new)."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(to_dict(self.e, self.session_open), indent=1), encoding="utf-8")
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
        self.e.end_day(None, None)
        self.session_open = False
        self.save()
