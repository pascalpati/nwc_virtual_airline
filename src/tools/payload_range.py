"""
payload_range.py — Payload-range curve and route viability per aircraft.

`range_nm` on every aircraft means the SAME thing: the manufacturer's range
with maximum structural payload.  Beyond that distance the aircraft trades
payload for fuel, the way freighter operators actually plan:

    distance ≤ range_nm             full payload (MZFW − OEW)
    range_nm < distance ≤ R_maxfuel  take-off weight capped at MTOW; every extra
                                     mile of fuel displaces payload
    R_maxfuel < distance ≤ R_ferry   tanks full; payload falls to zero at ferry range

The curve is built from published weights (OEW, MZFW, MTOW, MLW), the
published fuel capacity and the published max-payload range, using the
Breguet range equation  R = K · ln(W_start / W_end).  K (the aircraft's
range factor) is calibrated so the curve passes exactly through the
published max-payload range; the rest of the curve follows from the
weights and tank size.

Fuel planning per flight (matched to SimBrief's OFPs, checked 2026-12-20):
    reserve_kg     = fuel_burn_kg_hr × RESERVE_HRS   (30-min final reserve
                     + about 1 h to the alternate)
    contingency    = 5 % of trip fuel, at least 15 min of burn
    take-off fuel  = trip + contingency + reserve
Reserve and contingency are still on board at landing, so on short legs the
maximum landing weight caps the payload (SimBrief: "payload limited by MLW").

A leg is only worth flying if the payload the aircraft can still carry
pays for the flight with a margin (VIABILITY_MARGIN over break-even).
"""

from __future__ import annotations

import math
from typing import Optional

RESERVE_HRS: float      = 1.5    # final reserve (0.5 h) + alternate (~1 h), hours of burn
CONTINGENCY: float      = 0.05   # 5 % of trip fuel ...
CONTINGENCY_MIN_HRS: float = 0.25  # ... but at least 15 min of burn
VIABILITY_MARGIN: float = 1.20   # carryable payload must be ≥ 120 % of break-even


def _reserve_kg(burn: float) -> float:
    return burn * RESERVE_HRS


def range_factor(ac: dict) -> Optional[float]:
    """Breguet range factor K (nm), calibrated to the published max-payload range.

    At range_nm the aircraft leaves at MTOW with ZFW = MZFW (or with full tanks,
    if the tanks are smaller than MTOW − MZFW).
    """
    try:
        mtow, mzfw, r1 = float(ac["mtow_kg"]), float(ac["mzfw_kg"]), float(ac["range_nm"])
        burn = float(ac["fuel_burn_kg_hr"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (mtow and mzfw and r1 and burn):
        return None
    res = _reserve_kg(burn)
    tow = mtow
    cap = ac.get("fuel_capacity_kg")
    if cap and mtow - mzfw > cap:
        tow = mzfw + cap                      # tank-limited at max payload
    trip = min((tow - mzfw - res) / (1 + CONTINGENCY),          # 5 % contingency
               tow - mzfw - res - burn * CONTINGENCY_MIN_HRS)   # or the 15-min floor
    if trip <= 0:
        return None
    return r1 / math.log(tow / (tow - trip))


def payload_at(ac: dict, distance_nm: float,
               tow_limit_kg: Optional[float] = None,
               ldw_limit_kg: Optional[float] = None) -> Optional[int]:
    """Maximum payload (kg) for one leg; see payload_limit."""
    r = payload_limit(ac, distance_nm, tow_limit_kg, ldw_limit_kg)
    return None if r is None else r[0]


def payload_limit(ac: dict, distance_nm: float,
                  tow_limit_kg: Optional[float] = None,
                  ldw_limit_kg: Optional[float] = None) -> Optional[tuple[int, str]]:
    """Maximum payload (kg) for one leg of `distance_nm`, or None if the
    aircraft data is incomplete.  0 means the leg cannot be flown at all.

    tow_limit_kg / ldw_limit_kg are airport performance limits (high, hot or
    short-runway airports — see takeoff_performance.py); they cap MTOW / MLW.
    The range factor is still calibrated on the certified weights.

    Returns (payload kg, the limit that binds): "structural" (MZFW,
    or max_cargo_weight_kg where the aircraft can't load that much), "takeoff"
    (MTOW for this distance), "tank", "landing" (MLW, reserve still on board),
    "airport_takeoff" or "airport_landing" (an airport limit below MTOW/MLW)."""
    k = range_factor(ac)
    if k is None or not ac.get("oew_kg"):
        return None
    oew, mzfw, mtow = float(ac["oew_kg"]), float(ac["mzfw_kg"]), float(ac["mtow_kg"])
    mlw = float(ac.get("mlw_kg") or 0)
    airport_to = bool(tow_limit_kg) and float(tow_limit_kg) < mtow
    airport_ld = bool(ldw_limit_kg) and (not mlw or float(ldw_limit_kg) < mlw)
    if tow_limit_kg:
        mtow = min(mtow, float(tow_limit_kg))
    if ldw_limit_kg:
        mlw = min(mlw, float(ldw_limit_kg)) if mlw else float(ldw_limit_kg)
    cap = float(ac.get("fuel_capacity_kg") or 0)
    burn = float(ac["fuel_burn_kg_hr"])
    f = 1 - math.exp(-max(distance_nm, 0) / k)       # trip fuel / take-off weight

    def max_zfw(cont: float, res: float) -> tuple[float, str]:
        """Contingency as a fraction `cont` of trip fuel, plus fixed fuel `res`."""
        g = 1 - (1 + cont) * f                       # (ZFW + fixed fuel) / take-off weight
        if g <= 0:
            return 0.0, "airport_takeoff" if airport_to else "takeoff"
        limits = [(mzfw, "structural"),
                  (mtow * g - res, "airport_takeoff" if airport_to else "takeoff")]
        if cap:                                      # tank size
            limits.append(((cap - res) * g / ((1 + cont) * f) - res if f > 0 else mzfw, "tank"))
        if mlw:                                      # landing weight (reserve + contingency
            limits.append((mlw * g / (1 - f) - res,  # are still on board)
                           "airport_landing" if airport_ld else "landing"))
        return min(limits, key=lambda x: x[0])

    # contingency = max(5 % of trip, 15 min of burn): the larger one limits more
    res = _reserve_kg(burn)
    zfw, why = min(max_zfw(CONTINGENCY, res), max_zfw(0.0, res + burn * CONTINGENCY_MIN_HRS),
                   key=lambda x: x[0])
    payload, load_max = max(0, int(zfw - oew)), ac.get("max_cargo_weight_kg")
    if load_max and payload > load_max:              # the aircraft holds less than its weights allow
        return int(load_max), "structural"
    return payload, why


def curve_points(ac: dict) -> Optional[dict]:
    """The three corners of the payload-range diagram, for display and checks."""
    k = range_factor(ac)
    if k is None:
        return None
    full = payload_at(ac, 0)
    pts = {"max_payload_kg": full, "max_payload_range_nm": int(ac["range_nm"])}
    cap = ac.get("fuel_capacity_kg")
    lo, hi = float(ac["range_nm"]), 20000.0
    # ferry range: payload reaches 0
    while hi - lo > 1:
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if payload_at(ac, mid) > 0 else (lo, mid)
    pts["ferry_range_nm"] = int(lo)
    if cap:
        # max-fuel corner: last distance where take-off weight is still MTOW
        mtow, res = float(ac["mtow_kg"]), _reserve_kg(float(ac["fuel_burn_kg_hr"]))
        lo, hi = float(ac["range_nm"]), float(pts["ferry_range_nm"])
        while hi - lo > 1:
            mid = (lo + hi) / 2
            p = payload_at(ac, mid)
            fuel = mtow - float(ac["oew_kg"]) - p
            lo, hi = (mid, hi) if fuel < cap else (lo, mid)
        pts["max_fuel_range_nm"] = int(lo)
        pts["max_fuel_payload_kg"] = payload_at(ac, lo)
    return pts


def mix_yield_usd_per_kg(distance_nm: float, origin: dict, dest: dict) -> float:
    """Average revenue per kg on this leg for the cargo mix the origin generates
    (same type weights and demand bonus as job generation, neutral season)."""
    from src.tools.flight_calculator import calculate_revenue
    from src.tools.cargo_job_tool import cargo_type_weights
    types, weights = cargo_type_weights(origin)
    demand = origin.get("cargo_demand_index") or 50
    total = sum(
        w * calculate_revenue(1000, distance_nm, t, demand,
                              origin_country=origin.get("country_code"),
                              dest_country=dest.get("country_code"))
        for t, w in zip(types, weights))
    return total / sum(weights) / 1000


def breakeven_payload_kg(ac: dict, distance_nm: float,
                         origin: dict, dest: dict) -> Optional[float]:
    """Payload at which the origin's average cargo mix pays for the whole flight."""
    from src.tools.flight_calculator import calculate_total_profit
    burn = ac.get("fuel_burn_kg_hr")
    if not burn:
        return None
    yield_kg = mix_yield_usd_per_kg(distance_nm, origin, dest)
    def cost(p: float) -> float:
        profit, c = calculate_total_profit(0, distance_nm, burn, ac.get("airframe_icao") or ac.get("airframe", ""),
                                      origin.get("fuel_price_usd_per_kg"), origin, dest,
                                      payload_kg=p)
        return c["total"] if isinstance(c, dict) else -profit
    p_ref = 20000.0
    c0, c1 = cost(0), cost(p_ref)
    per_kg = max((c1 - c0) / p_ref, 0.0)              # handling scales with payload
    margin = yield_kg - per_kg
    if margin <= 0:
        return math.inf
    return c0 / margin


def airport_limits(ac: dict, origin: Optional[dict], dest: Optional[dict],
                   when=None, origin_oat_c: Optional[float] = None,
                   dest_oat_c: Optional[float] = None) -> dict:
    """Take-off limit at origin and landing limit at destination (kg or None)."""
    from src.tools.takeoff_performance import takeoff_limit_kg, landing_limit_kg
    to = takeoff_limit_kg(ac, origin, when, origin_oat_c) if origin else None
    ld = landing_limit_kg(ac, dest, when, dest_oat_c) if dest else None
    return {"tow_limit_kg": to["limit_kg"] if to else None,
            "tow_limited_by": to["limited_by"] if to else None,
            "ldw_limit_kg": ld["limit_kg"] if ld else None,
            "ldw_limited_by": ld["limited_by"] if ld else None}


def route_capability(ac: dict, distance_nm: float,
                     origin: Optional[dict] = None, dest: Optional[dict] = None,
                     when=None) -> dict:
    """Classify one aircraft on one leg.

    status:
      full             within max-payload range and no airport limit bites
      payload_limited  beyond max-payload range, or cut by a high/hot/short-runway
                       airport, but the reduced payload still pays (≥ margin)
      uneconomic       flyable, but the reduced payload cannot pay for the flight
      contract         an hourly-contract leg (data/contracts.json) for this type:
                       paid by block hour, so viable at any payload it can lift
      out_of_range     beyond ferry range (no payload at all)
      unknown          aircraft data incomplete
    """
    lim = airport_limits(ac, origin, dest, when)
    r = payload_limit(ac, distance_nm, lim["tow_limit_kg"], lim["ldw_limit_kg"])
    if r is None:
        return {"status": "unknown", "max_payload_kg": ac.get("max_cargo_weight_kg") or ac.get("max_kg")}
    cap, why = r
    full = payload_at(ac, distance_nm)                # same leg without airport limits
    out = {"max_payload_kg": cap, "distance_nm": round(distance_nm), "limited_by": why,
           "tow_limited_by": lim["tow_limited_by"], "ldw_limited_by": lim["ldw_limited_by"]}
    if cap < full:
        out["airport_limited"] = (f"take-off {lim['tow_limited_by']}"
                                  if lim["tow_limit_kg"] and lim["tow_limit_kg"] < float(ac["mtow_kg"])
                                  else f"landing {lim['ldw_limited_by']}")
    if cap <= 0:
        return {**out, "status": "out_of_range"}
    if origin and dest:
        from src.tools.contracts import contract_leg
        hit = contract_leg(origin.get("icao"), dest.get("icao"))
        if hit and ac.get("newsky_code") in hit[0]["aircraft_types"]:
            # Paid by the hour: any payload the aircraft can lift is viable.
            return {**out, "status": "contract", "contract_id": hit[0]["id"]}
    if distance_nm <= float(ac["range_nm"]) and cap >= full:
        return {**out, "status": "full"}
    if origin and dest:
        be = breakeven_payload_kg(ac, distance_nm, origin, dest)
        if be is not None:
            out["breakeven_kg"] = None if math.isinf(be) else round(be)
            if cap < be * VIABILITY_MARGIN:
                return {**out, "status": "uneconomic"}
    return {**out, "status": "payload_limited"}
