"""Simulated players for testing the economy (docs/economy_design.md).

Each policy picks one Mission per session (or None).  They stand in for how
a real player might play, so the simulation can show whether good choices
are rewarded and poor ones punished:

  smart      looks at every available aircraft, positioning included, and
             charters; flies the most profitable option it can afford
  smart_1    one revenue leg per session from wherever aircraft are; never
             positions (a player who just flies what is in front of them)
  planner    one leg per session, but may spend a session positioning an
             aircraft to where tomorrow's cargo pays better
  favourite  mostly flies the same type (B738F) from wherever it is; no
             positioning; takes charters only when already in place
  widebody   only flies the 777F, wherever it can make the most
  casual     closest to you: short weekday evenings (one leg) and longer
             weekends (two legs), plans positioning, loves charters, careful
             with widebodies when in debt, picks a good-enough option rather
             than the very best (see `casual` below)
  careless   picks a random available aircraft and flies its best leg
"""
from __future__ import annotations

import copy
import random
from typing import Callable, Optional

from src.economy.engine import Economy, Leg, Mission


def _fill(e: Economy, code: str, o: str, d: str) -> Leg:
    """fill_leg with nothing taken yet, memoised for the current day."""
    cache = e.__dict__.setdefault("_fill_cache", {})
    if cache.get("day") != e.day:
        cache.clear()
        cache["day"] = e.day
    key = (code, o, d)
    if key not in cache:
        cache[key] = e.fill_leg(code, o, d, set())
    return cache[key]


def _cargo_options(e: Economy, af, max_legs: int, allow_ferry: bool,
                   ferry_cargo_legs: int = 1) -> list[Mission]:
    """Cargo missions for one aircraft: up to max_legs cargo legs from where it
    is, and with allow_ferry an empty positioning leg to any airport followed
    by up to ferry_cargo_legs cargo legs (the board uses 2)."""
    w, opts = e.w, []
    here = af.location
    for d in w.routes_from.get(here, []):
        if not w.allowed(af.code, here, d):
            continue
        l1 = _fill(e, af.code, here, d)
        if l1.payload_kg <= 0:
            continue
        opts.append(Mission(af, [l1]))
        if max_legs >= 2:
            taken = {j["job_id"] for j in l1.jobs}
            for d2 in w.routes_from.get(d, []):
                if w.allowed(af.code, d, d2):
                    l2 = e.fill_leg(af.code, d, d2, taken)
                    if l2.payload_kg > 0:
                        opts.append(Mission(af, [l1, l2]))
    if allow_ferry and max_legs >= 2:
        for x, dests in w.routes_from.items():
            if x == here:
                continue
            for d in dests:
                if w.allowed(af.code, x, d):
                    l = _fill(e, af.code, x, d)
                    if l.payload_kg > 0:
                        opts.append(Mission(af, [Leg(here, x), l]))
                        if ferry_cargo_legs >= 2:
                            taken = {j["job_id"] for j in l.jobs}
                            for d2 in w.routes_from.get(d, []):
                                if w.allowed(af.code, d, d2):
                                    l2 = e.fill_leg(af.code, d, d2, taken)
                                    if l2.payload_kg > 0:
                                        opts.append(Mission(af, [Leg(here, x), l, l2]))
    return opts


def _charter_options(e: Economy, af, max_legs: int) -> list[Mission]:
    opts = []
    for ch in e.charters:
        if af.code not in ch["types"]:
            continue
        legs = [Leg(o, d, payload_kg=1) for o, d in ch["legs"]]   # payload>0 marks revenue legs
        for leg in legs:
            cap, _ = e.w.capacity(af.code, leg.o, leg.d, e.today)
            leg.payload_kg = round(cap * 0.7)
        if af.location != legs[0].o:
            legs.insert(0, Leg(af.location, legs[0].o))
        if len(legs) <= max_legs + 1:            # a charter may add its positioning leg
            opts.append(Mission(af, legs, kind="charter", charter=ch))
    return opts


def _best(e: Economy, missions: list[Mission]) -> Optional[Mission]:
    best, best_p = None, None
    for m in missions:
        res = e.evaluate(m)
        if res is None or not e.affordable(res):
            continue
        if best_p is None or res.profit > best_p:
            best, best_p = m, res.profit
    return best


def smart(e: Economy, max_legs: int = 2) -> Optional[Mission]:
    opts = []
    for af in e.available():
        opts += _cargo_options(e, af, max_legs, allow_ferry=True)
        opts += _charter_options(e, af, max_legs)
    return _best(e, opts)


def smart_1(e: Economy) -> Optional[Mission]:
    opts = []
    for af in e.available():
        opts += _cargo_options(e, af, 1, allow_ferry=False)
        opts += [m for m in _charter_options(e, af, 1) if m.airframe.location == m.legs[0].o]
    return _best(e, opts)


def _best_single_leg_profit(e: Economy, af, x: str) -> float:
    """Best one-leg profit an aircraft of af's type could make from x today."""
    cache = e.__dict__.setdefault("_from_cache", {})
    if cache.get("day") != e.day:
        cache.clear()
        cache["day"] = e.day
    key = (af.code, x)
    if key not in cache:
        best = None
        ghost = copy.copy(af)
        ghost.location = x
        for d in e.w.routes_from.get(x, []):
            if e.w.allowed(af.code, x, d):
                leg = _fill(e, af.code, x, d)
                res = e.evaluate(Mission(ghost, [leg])) if leg.payload_kg > 0 else None
                if res and (best is None or res.profit > best):
                    best = res.profit
        cache[key] = best if best is not None else float("-inf")
    return cache[key]


PLAN_AHEAD_DISCOUNT = 0.6   # tomorrow's best leg may be gone or worse


def planner(e: Economy) -> Optional[Mission]:
    best, best_score = None, None
    for af in e.available():
        opts = [(m, None) for m in _cargo_options(e, af, 1, allow_ferry=False)]
        opts += [(m, None) for m in _charter_options(e, af, 2)]
        for x in e.w.routes_from:
            if x == af.location:
                continue
            future = _best_single_leg_profit(e, af, x)
            if future > 0:
                opts.append((Mission(af, [Leg(af.location, x)]), future))
        for m, future in opts:
            res = e.evaluate(m)
            if res is None or not e.affordable(res):
                continue
            score = res.profit + (PLAN_AHEAD_DISCOUNT * future if future else 0)
            if best_score is None or score > best_score:
                best, best_score = m, score
    return best


def favourite(e: Economy, code: str = "B738F") -> Optional[Mission]:
    mine = [a for a in e.available() if a.code == code]
    if e.rng.random() < 0.2:                     # now and then try something else
        mine = e.available()
    opts = []
    for af in mine:
        opts += _cargo_options(e, af, 2, allow_ferry=False)
        opts += [m for m in _charter_options(e, af, 2) if m.airframe.location == m.legs[0].o]
    return _best(e, opts)


def widebody(e: Economy) -> Optional[Mission]:
    opts = []
    for af in e.available():
        if af.code == "B772F":
            opts += _cargo_options(e, af, 2, allow_ferry=True)
    return _best(e, opts)


def _casual_session(e: Economy, cfg: dict) -> dict:
    r, acc = e.rng.random(), 0.0
    for s in cfg["sessions"]:
        acc += s["share"]
        if r < acc:
            return s
    return cfg["sessions"][-1]


def casual(e: Economy) -> Optional[Mission]:
    """A real part-time player (profile in data/economy.json players.casual).

    1. Time decides the session: a weekday evening allows one leg of up to
       ~4.5 block hours; a weekend allows two legs (positioning counts) up to
       ~10 hours.
    2. Positioning is planned: a ferry is scored by what the aircraft could
       earn from there next session, discounted (the cargo may be gone).
    3. Charters are favourites: a profitable charter scores a bonus.
    4. Cash caution: while in the credit line, a widebody is hired only for a
       clearly profitable mission.
    5. Good enough, not perfect: one of the top few options scoring within
       `good_enough_pct` of the best is picked at random.
    """
    cfg = e.p["players"]["casual"]
    sess = _casual_session(e, cfg)
    max_legs, max_bh = sess["max_legs"], sess["max_block_hours"]
    discount = cfg["plan_ahead_discount"]

    scored = []
    for af in e.available():
        opts = [(m, 0.0) for m in _cargo_options(e, af, max_legs, allow_ferry=max_legs >= 2)]
        opts += [(m, 0.0) for m in _charter_options(e, af, max_legs)]
        for x in e.w.routes_from:
            if x != af.location:
                future = _best_single_leg_profit(e, af, x)
                if future > 0:
                    opts.append((Mission(af, [Leg(af.location, x)]), discount * future))
        for ch in e.charters:                    # position toward an open charter
            start = ch["legs"][0][0]
            if af.code in ch["types"] and af.location != start:
                ghost = copy.copy(af)
                ghost.location = start
                best_ch = max((r.profit for r in map(e.evaluate, _charter_options(e, ghost, 2)) if r),
                              default=0.0)
                if best_ch > 0:
                    bonus = 1 + cfg["charter_bonus_pct"] / 100
                    opts.append((Mission(af, [Leg(af.location, start)]), discount * bonus * best_ch))
        for m, future in opts:
            res = e.evaluate(m)
            if res is None or res.block_hours > max_bh or not e.affordable(res):
                continue
            margin = res.profit / res.revenue if res.revenue else -1.0
            if (e.cash < 0 and af.code in cfg["widebody_types"]
                    and m.legs[-1].payload_kg > 0
                    and margin < cfg["in_credit_min_margin_pct_widebody"] / 100):
                continue
            score = res.profit + future
            if m.charter and res.profit > 0:
                score += res.profit * cfg["charter_bonus_pct"] / 100
            scored.append((score, m))
    if not scored:
        return None
    scored.sort(key=lambda t: t[0], reverse=True)
    best = scored[0][0]
    if best <= 0:
        return scored[0][1]
    floor = best * cfg["good_enough_pct"] / 100
    shortlist = [m for s, m in scored[:cfg["shortlist"]] if s >= floor]
    return e.rng.choice(shortlist)


def careless(e: Economy) -> Optional[Mission]:
    pool = e.available()
    e.rng.shuffle(pool)
    for af in pool:
        m = _best(e, _cargo_options(e, af, 1, allow_ferry=False))
        if m:
            return m
    return None


POLICIES: dict[str, Callable[[Economy], Optional[Mission]]] = {
    "smart": smart, "smart_1": smart_1, "planner": planner, "favourite": favourite,
    "widebody": widebody, "casual": casual, "careless": careless,
}
