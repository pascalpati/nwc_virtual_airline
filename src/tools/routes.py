"""
routes.py — The NWC route network, read from data/routes.json.

data/routes.json is the single source of truth for which routes NWC flies.
It is generated from a Newsky schedule export by
scripts/import_newsky_schedules.py and is never edited by hand.

scripts/seed_graph.py turns these routes into (Airport)-[:CONNECTS]->(Airport)
edges, and every other part of the system (cargo generation, the cargo agent,
flight planning, the web map) reads the network from those edges.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

ROUTES_PATH = Path(__file__).resolve().parents[2] / "data" / "routes.json"


def load_routes(path: Optional[Path] = None) -> list[dict]:
    """Return every scheduled route in routes.json (one entry per flight number).

    Each entry: {number, dep, arr, duration_min, days, airframes}
    """
    with open(path or ROUTES_PATH, encoding="utf-8") as f:
        return json.load(f)["routes"]


def route_pairs(routes: list[dict]) -> dict[tuple[str, str], dict]:
    """Merge schedules into one entry per directed airport pair.

    Returns {(dep, arr): {"numbers": [...], "airframes": [...], "duration_min": int}}.
    Several flight numbers on the same pair are merged; their allowed
    airframes are combined and the shortest block time is kept.
    """
    pairs: dict[tuple[str, str], dict] = {}
    for r in routes:
        key = (r["dep"], r["arr"])
        p = pairs.setdefault(key, {"numbers": [], "airframes": [], "duration_min": r["duration_min"]})
        p["numbers"].append(r["number"])
        for a in r["airframes"]:
            if a not in p["airframes"]:
                p["airframes"].append(a)
        p["duration_min"] = min(p["duration_min"], r["duration_min"])
    return pairs


def route_airports(routes: list[dict]) -> set[str]:
    """Every airport ICAO used by at least one route."""
    return {r["dep"] for r in routes} | {r["arr"] for r in routes}


def infer_tier(distance_nm: float) -> str:
    """Classify a route by great-circle distance."""
    if distance_nm < 250:
        return "stol"
    if distance_nm < 600:
        return "feeder"
    if distance_nm < 3_000:
        return "regional"
    return "intercontinental"


# Newsky airframe groups used in schedules → Newsky aircraft codes.
AIRFRAME_GROUPS: dict[str, list[str]] = {
    "cargo_xl": ["B772F", "MD11F"],
    "cargo_m":  ["B738F"],
    "cargo_s":  ["RJ1HQT"],
}


def allowed_types(airframes: list[str]) -> list[str]:
    """Expand a schedule's airframes (codes and/or groups) to aircraft codes."""
    out: list[str] = []
    for a in airframes or []:
        for code in AIRFRAME_GROUPS.get(a, [a]):
            if code not in out:
                out.append(code)
    return out


def route_payload_status(distance_nm: float, origin: dict, dest: dict,
                         airframes: list[str], fleet: list[dict]) -> dict:
    """Payload-range status of one scheduled route for each allowed aircraft type.

    Returns {"by_type": {code: capability}, "status": best, "max_payload_kg": best}
    where the best status ranks contract > full > payload_limited > uneconomic > out_of_range.
    """
    from src.tools.payload_range import route_capability
    by_code: dict[str, dict] = {}
    for ac in fleet:
        if ac.get("status") == "active" and ac.get("newsky_code") not in by_code:
            by_code[ac["newsky_code"]] = ac
    rank = {"contract": 0, "full": 1, "payload_limited": 2, "uneconomic": 3,
            "out_of_range": 4, "unknown": 5}
    by_type = {code: route_capability(by_code[code], distance_nm, origin, dest)
               for code in allowed_types(airframes) if code in by_code}
    if not by_type:
        return {"by_type": {}, "status": "no_aircraft", "max_payload_kg": 0}
    best = min(by_type.values(), key=lambda c: (rank[c["status"]], -(c.get("max_payload_kg") or 0)))
    viable = [c.get("max_payload_kg") or 0 for c in by_type.values()
              if c["status"] in ("contract", "full", "payload_limited")]
    flyable = [c.get("max_payload_kg") or 0 for c in by_type.values()
               if c["status"] != "out_of_range"]
    return {"by_type": by_type, "status": best["status"],
            "max_payload_kg": max(viable) if viable else max(flyable, default=0)}
