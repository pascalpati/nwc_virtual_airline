"""Dispatch board logic (todo 13.3): what can be flown this session.

Turns the company state into plain dicts for the board page:
  board(e)              company figures, aircraft, airports with open cargo, charters
  session_options(e)    ranked missions per available aircraft: cargo (1–2 legs,
                        or position + leg), charters, and positioning flights
  custom_mission(e, …)  any aircraft and up to a few destinations; cargo is
                        loaded automatically on legs scheduled for the type,
                        other legs fly empty (positioning)
"""
from __future__ import annotations

from typing import Optional

from src.economy.engine import Economy, Leg, Mission, Result
from src.economy.policies import (
    PLAN_AHEAD_DISCOUNT, _best_single_leg_profit, _cargo_options, _charter_options,
)


# ── serialisation ────────────────────────────────────────────────────────────

_ELEV = lambda ap: f"{ap['elevation_ft']:,} ft elevation" if ap.get("elevation_ft") else ""


def cap_reason(e: Economy, code: str, o: str, d: str) -> tuple[str, str]:
    """(full reason, short tag) for what caps the payload on o→d, or ("", "")
    when the aircraft's structural maximum (MZFW − OEW) is the limit."""
    c = e.w.capacity_info(code, o, d, e.today)
    why = c.get("limited_by")
    spec = e.w.spec_by_code[code]
    structural = float(spec["mzfw_kg"]) - float(spec["oew_kg"])
    if not why or why == "structural":
        return "", ""
    plane = f"aircraft max {structural / 1000:.1f} t"
    if why == "landing":
        return (f"Capped by landing weight: reserve and contingency fuel are still on board at "
                f"landing ({plane})", "landing weight")
    if why == "takeoff":
        return (f"Capped by take-off weight: fuel for {e.w.nm(o, d):,.0f} nm ({plane})", "range")
    if why == "tank":
        return f"Capped by fuel tank capacity for {e.w.nm(o, d):,.0f} nm ({plane})", "fuel tanks"
    ap = e.w.airports[o if why == "airport_takeoff" else d]
    city = ap.get("city") or ap["icao"]
    if why == "airport_takeoff":
        factor = {"runway": f"{ap.get('longest_runway_ft', 0):,} ft runway at {_ELEV(ap)}",
                  "climb": "climb performance" + (" over high terrain" if ap.get("terrain_limited") else "")
                           + f" at {_ELEV(ap)}",
                  "tyre_speed": f"tyre speed limit at {_ELEV(ap)}"}.get(c.get("tow_limited_by"), _ELEV(ap))
        short = {"runway": "runway", "climb": "climb", "tyre_speed": "tyre speed"}.get(c.get("tow_limited_by"), "take-off")
        return f"Capped by take-off at {city} ({ap['icao']}): {factor} ({plane})", f"{city} {short}"
    return (f"Capped by landing at {city} ({ap['icao']}): {ap.get('longest_runway_ft', 0):,} ft runway "
            f"at {_ELEV(ap)} ({plane})", f"{city} landing")


def _leg_dict(e: Economy, code: str, leg: Leg, charter: Optional[dict]) -> dict:
    s = e.w.leg_static(code, leg.o, leg.d)
    cap, _ = e.w.capacity(code, leg.o, leg.d, e.today)
    reason, short = cap_reason(e, code, leg.o, leg.d)
    jobs = [{"cargo_type": j["cargo_type"], "weight_kg": j["weight_kg"],
             "revenue_usd": round(j["revenue_usd"] * e.market), "expire_day": j["expire_day"]}
            for j in leg.jobs]
    return {"o": leg.o, "d": leg.d, "nm": round(s["nm"]), "block_hours": round(s["bh"], 2),
            "payload_kg": round(leg.payload_kg), "capacity_kg": round(cap),
            "cap_reason": reason, "cap_short": short,
            "load_pct": round(100 * leg.payload_kg / cap) if cap else 0,
            "revenue_usd": round(leg.revenue * e.market), "jobs": jobs,
            "kind": "charter" if charter and leg.payload_kg > 0 else ("cargo" if leg.payload_kg > 0 else "ferry")}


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
        "legs": [_leg_dict(e, af.code, l, m.charter) for l in m.legs],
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

def session_options(e: Economy, airframe: Optional[str] = None, max_legs: int = 2,
                    per_airframe: int = 6) -> list[tuple[Mission, dict]]:
    """Best missions for each available aircraft (or one), best score first."""
    out: list[tuple[Mission, dict]] = []
    for af in e.available():
        if airframe and af.name != airframe:
            continue
        cands: list[tuple[Mission, float]] = [(m, 0.0) for m in _cargo_options(e, af, max_legs, True)]
        cands += [(m, 0.0) for m in _charter_options(e, af, max_legs)]
        for x in e.w.routes_from:
            if x != af.location:
                future = _best_single_leg_profit(e, af, x)
                if future > 0:
                    cands.append((Mission(af, [Leg(af.location, x)]), PLAN_AHEAD_DISCOUNT * future))
        mine = []
        for m, outlook in cands:
            res = e.evaluate(m)
            if res is not None:
                mine.append((m, mission_dict(e, m, res, outlook)))
        mine.sort(key=lambda t: t[1]["score"], reverse=True)
        out += _diverse(mine, per_airframe)
    out.sort(key=lambda t: t[1]["score"], reverse=True)
    for m, d in out:
        _add_ferry(e, m, d)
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


def _diverse(ranked: list[tuple[Mission, dict]], n: int) -> list[tuple[Mission, dict]]:
    """Top n, but at most two positioning flights so cargo options stay visible."""
    keep, pos = [], 0
    for m, d in ranked:
        if d["kind"] == "position":
            if pos >= 2:
                continue
            pos += 1
        keep.append((m, d))
        if len(keep) == n:
            break
    return keep


def custom_mission(e: Economy, airframe: str, dests: list[str]) -> tuple[Optional[Mission], Optional[dict], str]:
    """(mission, dict, error) for an aircraft flying to each of `dests` in turn."""
    af = next((a for a in e.airframes if a.name == airframe), None)
    if af is None:
        return None, None, f"unknown aircraft {airframe}"
    if af.available_day > e.day:
        return None, None, f"{af.name} is in maintenance until company day {af.available_day}"
    if not dests:
        return None, None, "choose at least one destination"
    legs, here, taken = [], af.location, set()
    for d in dests:
        if d not in e.w.airports:
            return None, None, f"unknown airport {d}"
        if d == here:
            return None, None, f"leg {here} → {d} goes nowhere"
        if e.w.allowed(af.code, here, d):
            leg = e.fill_leg(af.code, here, d, taken)
            taken |= {j["job_id"] for j in leg.jobs}
        else:
            leg = Leg(here, d)                    # not scheduled for this type: positioning only
        legs.append(leg)
        here = d
    m = Mission(af, legs)
    res = e.evaluate(m)
    if res is None:
        return None, None, ("out of range, over an airport limit, or over the session's "
                            f"{e.p['session']['max_block_hours']} block hours")
    d = mission_dict(e, m, res)
    _add_ferry(e, m, d)
    return m, d, ""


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
            "overhead_per_day": c["overhead_usd_per_day"],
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
