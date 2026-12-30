"""Dispatch board logic (todo 13.3): what can be flown this session.

Turns the company state into plain dicts for the board page:
  board(e)              company figures, aircraft, airports with open cargo, charters
  session_options(e)    what the aircraft can fly from where they stand: single
                        cargo runs, charters and (for one aircraft) positioning
  remote_runs(e)        single cargo runs where no aircraft of the type stands
  custom_mission(e, …)  any aircraft and up to a few destinations; cargo is
                        loaded automatically on legs scheduled for the type,
                        other legs fly empty (positioning)
"""
from __future__ import annotations

from typing import Optional

from src.economy.engine import Economy, Leg, Mission, Result, _best_load, remove_jobs, volume
from src.economy.policies import (
    PLAN_AHEAD_DISCOUNT, _best_single_leg_profit, _cargo_options, _charter_options,
)


# ── serialisation ────────────────────────────────────────────────────────────

_ELEV = lambda ap: f"{ap['elevation_ft']:,} ft" if ap.get("elevation_ft") else ""


def limit_cause(e: Economy, code: str, o: str, d: str) -> str:
    """Short cause of the leg's payload limit ("" if it is the aircraft's
    structural maximum), e.g. "Bogotá runway at 8,361 ft"."""
    c = e.w.capacity_info(code, o, d, e.today)
    why = c.get("limited_by")
    if why == "landing":
        return "landing weight (reserve fuel on board)"
    if why == "takeoff":
        return f"take-off weight for {e.w.nm(o, d):,.0f} nm"
    if why == "tank":
        return f"fuel tanks for {e.w.nm(o, d):,.0f} nm"
    if why in ("airport_takeoff", "airport_landing"):
        ap = e.w.airports[o if why == "airport_takeoff" else d]
        city = ap.get("city") or ap["icao"]
        if why == "airport_landing":
            return f"{city} landing runway at {_ELEV(ap)}"
        what = {"runway": "runway", "climb": "climb" + (" over terrain" if ap.get("terrain_limited") else ""),
                "tyre_speed": "tyre-speed limit"}.get(c.get("tow_limited_by"), "take-off")
        return f"{city} {what} at {_ELEV(ap)}"
    return ""


def _cargo_note(e: Economy, code: str, leg: Leg, cap: float, taken=()) -> dict:
    """What a cargo leg leaves on the ground, and why:
    kind "all"   — everything on offer on the route is loaded
         "limit" — the leg's payload limit (below the aircraft's structural
                   maximum) left cargo behind that would otherwise fit
         "hold"  — the hold is full before the weight limit is reached
         "fit"   — the aircraft is full, or the rest travels whole and doesn't fit"""
    offered = remove_jobs(e.jobs.get((leg.o, leg.d), []), taken)     # without what earlier legs carry
    offered_kg = sum(j["weight_kg"] for j in offered)
    left = max(0.0, offered_kg - leg.payload_kg)
    out = {"offered_kg": round(offered_kg), "left_kg": round(left)}
    if left < 1:
        return {**out, "note_kind": "all", "note": f"All the cargo on offer on this route · room for {cap / 1000:.1f} t",
                "tag": "all cargo on offer"}
    spec = e.w.spec_by_code[code]
    structural = float(spec["max_cargo_weight_kg"])
    cause = limit_cause(e, code, leg.o, leg.d)
    split, hold = e.p["market"].get("split"), e.w.hold(code)
    could = sum(j["weight_kg"] for j in _best_load(offered, structural, split, hold)) if cause else 0
    if cause and could > leg.payload_kg + 1:
        return {**out, "note_kind": "limit",
                "note": f"{left / 1000:.1f} t left behind: max {cap / 1000:.1f} t here, {cause}",
                "tag": f"{left / 1000:.1f} t left ({cause.split(' at ')[0].split(' (')[0]})"}
    if sum(j["revenue_usd"] for j in _best_load(offered, cap, split)) > leg.revenue + 1:      # more would go by weight
        return {**out, "note_kind": "hold",
                "note": f"{left / 1000:.1f} t left behind: the hold is full ({volume(leg.jobs):.0f} of {hold:.0f} m³)",
                "tag": f"{left / 1000:.1f} t left (hold full)"}
    why = "the aircraft is full" if cap - leg.payload_kg < e.p["market"].get("split", {}).get("min_piece_kg", 0) else \
          "it won't fit with the rest"
    return {**out, "note_kind": "fit",
            "note": f"{left / 1000:.1f} t left behind: {why} (max {cap / 1000:.1f} t"
                    + (f", {cause.split(' (')[0]}" if cause else "") + ")",
            "tag": f"{left / 1000:.1f} t left"}


def _piece(j: dict) -> dict:
    """For a piece of a split shipment: the full weight, and whether it lost its rush premium."""
    return {"whole_kg": round(j["whole_kg"]), "was_rush": bool(j.get("was_rush"))} if "whole_kg" in j else {}


def _leg_dict(e: Economy, code: str, leg: Leg, charter: Optional[dict], taken=()) -> dict:
    s = e.w.leg_static(code, leg.o, leg.d)
    cap, _ = e.w.capacity(code, leg.o, leg.d, e.today)
    jobs = [{"cargo_type": j["cargo_type"], "weight_kg": j["weight_kg"],
             "revenue_usd": round(j["revenue_usd"] * e.market), "expire_day": j["expire_day"],
             **_piece(j)} for j in leg.jobs]
    return {"o": leg.o, "d": leg.d, "nm": round(s["nm"]), "block_hours": round(s["bh"], 2),
            "payload_kg": round(leg.payload_kg), "capacity_kg": round(cap),
            "volume_m3": None if charter else round(volume(leg.jobs)), "hold_m3": round(e.w.hold(code)),
            "load_pct": round(100 * leg.payload_kg / cap) if cap else 0,
            "revenue_usd": round(leg.revenue * e.market), "jobs": jobs,
            "kind": "charter" if charter and leg.payload_kg > 0 else ("cargo" if leg.payload_kg > 0 else "ferry"),
            **(_cargo_note(e, code, leg, cap, taken) if leg.payload_kg > 0 and not charter else {})}


def mission_dict(e: Economy, m: Mission, res: Result, outlook: float = 0.0) -> dict:
    af = m.airframe
    kinds = {l.payload_kg > 0 for l in m.legs}
    kind = ("charter" if m.charter else
            "position" if kinds == {False} else
            "position+cargo" if kinds == {False, True} else "cargo")
    return {
        "airframe": af.name, "code": af.code, "from": af.location, "kind": kind,
        "charter": ({"contract_id": m.charter["contract_id"], "customer": m.charter["customer"],
                     "price": m.charter["price"], "expire_day": m.charter["expire_day"]}
                    if m.charter else None),
        "legs": [_leg_dict(e, af.code, l, m.charter,
                           [j for p in m.legs[:i] if (p.o, p.d) == (l.o, l.d) for j in p.jobs])
                 for i, l in enumerate(m.legs)],
        "route": " → ".join([m.legs[0].o] + [l.d for l in m.legs]),
        "revenue": round(res.revenue), "hire": round(res.hire), "fuel": round(res.fuel),
        "fees": round(res.fees), "insurance": round(res.insurance), "commission": round(res.commission),
        "cash_cost": round(res.cash_cost), "profit": round(res.profit),
        "margin_pct": round(100 * res.profit / res.revenue, 1) if res.revenue else None,
        "block_hours": round(res.block_hours, 2), "ferry_hours": round(res.ferry_hours, 2),
        "load_pct": round(100 * res.payload_kg / res.capacity_kg) if res.capacity_kg else 0,
        "outlook": round(outlook),            # positioning: discounted best leg from the new place
        "score": round(res.profit + outlook),
        "affordable": e.affordable(res),
    }


# ── options ──────────────────────────────────────────────────────────────────

def session_options(e: Economy, airframe: Optional[str] = None) -> list[tuple[Mission, dict]]:
    """What can be flown right now, best first: single-leg cargo runs from where
    the aircraft stand, and charters. Longer trips are the player's to build
    (custom_mission). Aircraft of one type at one airport are the same offer.
    For one aircraft: also the best places to position it to."""
    best: dict = {}
    for af in e.available():
        if airframe and af.name != airframe:
            continue
        for m in _cargo_options(e, af, 1, False) + _charter_options(e, af, 2):
            res = e.evaluate(m, per_leg_cap=True)        # legs may be flown in different sessions
            if res is None:
                continue
            key = (af.code, id(m.charter)) if m.charter else (af.code, m.legs[0].o, m.legs[0].d)
            if key not in best or res.profit > best[key][1].profit:
                best[key] = (m, res)
    out = [(m, mission_dict(e, m, res)) for m, res in best.values()]
    out.sort(key=lambda t: t[1]["profit"], reverse=True)
    if airframe:
        out += _positioning(e, airframe)
    for m, d in out:
        d["here"] = True
        _add_ferry(e, m, d)
    return out


def _positioning(e: Economy, airframe: str, n: int = 4) -> list[tuple[Mission, dict]]:
    """Empty flights to where this aircraft would find the best cargo."""
    out = []
    for af in e.available():
        for x in e.w.routes_from if af.name == airframe else ():
            future = _best_single_leg_profit(e, af, x) if x != af.location else 0
            m = Mission(af, [Leg(af.location, x)])
            res = e.evaluate(m, per_leg_cap=True) if future > 0 else None
            if res:
                out.append((m, mission_dict(e, m, res, PLAN_AHEAD_DISCOUNT * future)))
    return sorted(out, key=lambda t: t[1]["score"], reverse=True)[:n]


def remote_runs(e: Economy) -> list[tuple[Mission, dict]]:
    """Single-leg cargo runs from airports where no aircraft of the type stands:
    the run's own result, and under "position" the aircraft that could be
    brought there at the best total (None: none can reach it in one flight).
    Not flyable as they are; the player adds them to a trip."""
    fleet: dict = {}
    for af in e.available():
        fleet.setdefault(af.code, []).append(af)
    out = []
    for (o, d), jobs in e.jobs.items():
        for code, afs in fleet.items():
            if not jobs or not e.w.allowed(code, o, d) or any(a.location == o for a in afs):
                continue
            leg = e.fill_leg(code, o, d, set())
            run = Mission(afs[0], [leg])
            res = e.evaluate(run, per_leg_cap=True) if leg.payload_kg > 0 else None
            if res is None:
                continue
            x = dict(mission_dict(e, run, res), airframe=None, here=False, position=None, ferry_profit=None, cargo_gain=None)
            for af in afs:
                # the way there carries cargo too when that route has some, as in custom_mission
                way = e.fill_leg(code, af.location, o, set()) if e.w.allowed(code, af.location, o) else Leg(af.location, o)
                trip = e.evaluate(Mission(af, [way, leg]), per_leg_cap=True)
                if trip and (x["position"] is None or trip.profit > x["position"]["profit"]):
                    x["position"] = {"airframe": af.name, "from": af.location, "nm": round(e.w.nm(af.location, o)),
                                     "cargo_kg": round(way.payload_kg), "profit": round(trip.profit)}
            out.append((run, x))
    out.sort(key=lambda t: t[1]["profit"], reverse=True)
    return out


def _add_ferry(e: Economy, m: Mission, d: dict) -> None:
    """What flying the same legs empty would cost, so a loss-making cargo flight
    can be compared with just positioning the aircraft there."""
    d["ferry_profit"] = d["cargo_gain"] = None
    if not any(l.payload_kg > 0 for l in m.legs):
        return
    res = e.evaluate(Mission(m.airframe, [Leg(l.o, l.d) for l in m.legs]))
    if res is not None:
        d["ferry_profit"] = round(res.profit)
        d["cargo_gain"] = d["profit"] - d["ferry_profit"]


def custom_mission(e: Economy, airframe: str, dests: list[str]) -> tuple[Optional[Mission], Optional[dict], str]:
    """(mission, dict, error) for an aircraft flying to each of `dests` in turn."""
    af = next((a for a in e.airframes if a.name == airframe), None)
    if af is None:
        return None, None, f"unknown aircraft {airframe}"
    if af.available_day > e.day:
        return None, None, f"{af.name} is in maintenance until company day {af.available_day}"
    if not dests:
        return None, None, "choose at least one destination"
    if len(dests) > e.p["session"]["max_legs"]:
        return None, None, f"a mission has at most {e.p['session']['max_legs']} legs, positioning included"
    legs, here, taken = [], af.location, []
    for d in dests:
        if d not in e.w.airports:
            return None, None, f"unknown airport {d}"
        if d == here:
            return None, None, f"leg {here} → {d} goes nowhere"
        if e.w.allowed(af.code, here, d):
            leg = e.fill_leg(af.code, here, d, taken)
            taken += leg.jobs
        else:
            leg = Leg(here, d)                    # not scheduled for this type: positioning only
        legs.append(leg)
        here = d
    m = Mission(af, legs)
    res = e.evaluate(m, per_leg_cap=True)
    if res is None:
        return None, None, ("out of range, over an airport limit, or a leg over "
                            f"{e.p['session']['max_block_hours']} block hours")
    d = mission_dict(e, m, res)
    _add_ferry(e, m, d)
    return m, d, ""


def mission_view(co) -> Optional[dict]:
    """The accepted mission for the board: legs flown and to fly, and what the
    next leg costs (or why it can't be flown now)."""
    ms = co.mission
    if not ms:
        return None
    e = co.e
    af = next(a for a in e.airframes if a.name == ms["airframe"])
    nxt = co.next_leg()
    res, why = co.leg_check()
    legs = []
    for i, x in enumerate(ms["legs"]):
        s = e.w.leg_static(af.code, x["o"], x["d"])
        legs.append({"o": x["o"], "d": x["d"], "nm": round(e.w.nm(x["o"], x["d"])), "block_hours": round(s["bh"], 2),
                     "payload_kg": round(x["payload_kg"]), "revenue_usd": round(x["revenue_usd"]),
                     "volume_m3": None if ms["charter"] else round(volume(x["jobs"])), "hold_m3": round(e.w.hold(af.code)),
                     "jobs": [{"cargo_type": j["cargo_type"], "weight_kg": j["weight_kg"], **_piece(j)} for j in x["jobs"]],
                     "kind": "charter" if ms["charter"] and x["payload_kg"] > 0 else ("cargo" if x["payload_kg"] > 0 else "ferry"),
                     "flown_day": x["flown_day"], "profit": x["profit"], "next": i == nxt})
    sess = ms["session"] if ms["session"]["day"] == e.day else {"legs": [], "block_hours": 0.0}
    return {"airframe": af.name, "code": af.code, "location": af.location, "accepted_day": ms["accepted_day"],
            "charter": ms["charter"]["customer"] if ms["charter"] else None, "legs": legs,
            "route": " → ".join([ms["legs"][0]["o"]] + [x["d"] for x in ms["legs"]]),
            "estimate_profit": ms["estimate"]["profit"],
            "profit_so_far": sum(x["profit"] or 0 for x in ms["legs"]),
            "session_legs": len(sess["legs"]), "session_block_hours": round(sess["block_hours"], 2),
            "max_block_hours": e.p["session"]["max_block_hours"],
            "next": nxt, "next_profit": round(res.profit) if res else None,
            "next_cash_cost": round(res.cash_cost) if res else None, "next_blocked": why,
            "plan": co.leg_plan(), "released": bool(co.flight)}


# ── board ────────────────────────────────────────────────────────────────────

TYPES = ("B772F", "MD11F", "B738F", "RJ1HQT")      # largest first

def board(e: Economy, session_open: bool) -> dict:
    c = e.p["company"]
    airports = {}
    for (o, d), js in e.jobs.items():
        if not js:
            continue
        a = airports.setdefault(o, {"jobs": 0, "kg": 0, "value": 0, "dests": {}})
        a["jobs"] += len(js)
        kg = sum(j["weight_kg"] for j in js)
        val = sum(j["revenue_usd"] for j in js) * e.market
        a["kg"] += kg
        a["value"] += val
        a["dests"][d] = {"jobs": len(js), "kg": round(kg), "value": round(val)}
    ap_out = []
    for icao, ap in e.w.airports.items():
        x = airports.get(icao, {"jobs": 0, "kg": 0, "value": 0, "dests": {}})
        ap_out.append({"icao": icao, "name": ap["name"], "city": ap.get("city"), "lat": ap["lat"],
                       "lon": ap["lon"], "role": ap.get("node_role"), "jobs": x["jobs"],
                       "kg": round(x["kg"]), "value": round(x["value"]), "dests": x["dests"],
                       "routes": {d: [t for t in TYPES if e.w.allowed(t, icao, d)]
                                  for d in sorted(e.w.routes_from.get(icao, []))}})
    return {
        "company": {
            "day": e.day, "date": e.today.isoformat(), "session_open": session_open,
            "bankrupt": e.bankrupt_day is not None,
            "cash": round(e.cash), "receivables": round(e.receivable_total), "equity": round(e.equity),
            "credit_line": c["credit_line_usd"],
            "headroom": round(e.cash + c["credit_line_usd"]),
            "reputation": round(e.reputation, 1), "market_share_pct": round(100 * e.market_share, 1),
            "market_index": round(e.market, 3), "fuel_index": round(e.fuel_index, 3),
            "overhead_per_day": c["overhead_usd_per_day"], "receivable_days": c["receivable_days"],
            "max_legs": e.p["session"]["max_legs"],
            "start_capital": c["start_capital_usd"],
        },
        "airframes": [{"name": a.name, "code": a.code, "location": a.location,
                       "bh_since_check": round(a.bh_since_check, 1),
                       "check_every_bh": e.p["maintenance"]["check_every_bh"][a.code],
                       "available": a.available_day <= e.day, "available_day": a.available_day,
                       "hire_per_bh": e.p["hire"]["types"][a.code]["usd_per_bh"],
                       "min_bh": e.p["hire"]["types"][a.code]["min_bh"]}
                      for a in e.airframes],
        "airports": ap_out,
        "charters": [{"contract_id": ch["contract_id"], "customer": ch["customer"],
                      "legs": [list(l) for l in ch["legs"]], "types": ch["types"],
                      "price": ch["price"], "expire_day": ch["expire_day"],
                      "days_left": ch["expire_day"] - e.day + 1} for ch in e.charters],
        "history": e.history[-60:],
        "ledger": e.ledger[-40:],
        "counts": e.counts,
    }
