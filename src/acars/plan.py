"""The mandatory SimBrief plan for a leg: read it back and check it.

No SimBrief plan, no flight. `read_plan` asks for exactly one plan ID and
never falls back to the latest plan. The ID is the same every time an
aircraft flies the same route, so `check_plan` also looks at the plan's age
and contents.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

import requests

from src.integrations.simbrief_client import BRIEFING_BASE, FLIGHTPLANS_BASE

CARGO_TOLERANCE_KG = 100
LB = 0.45359237


def read_plan(static_id: str, auth) -> Optional[dict]:
    """The plan saved under static_id, or None when SimBrief has none."""
    r = requests.get(f"{FLIGHTPLANS_BASE}/{static_id}", timeout=30,
                     headers={"Authorization": f"Bearer {auth.get_access_token()}", "Accept": "application/json"})
    if r.status_code == 404 or (r.status_code == 400 and "NO_OFP_FOUND" in r.text):
        return None
    if not r.ok:
        raise RuntimeError(f"SimBrief error {r.status_code}: {r.text[:200]}")
    return from_ofp(r.json())


def _hours(hms: str) -> float:
    h, m, s = (int(x) for x in str(hms).split(":"))
    return h + m / 60 + s / 3600


def from_ofp(d: dict) -> dict:
    """The few figures NWC needs from SimBrief's plan, in kg and hours."""
    try:
        k = LB if str(d["params"].get("units", "kgs")).lower().startswith("lb") else 1.0
        w, f = d["weights"], d["fuel"]
        kg = lambda x: round(float(x) * k)                      # noqa: E731
        made = datetime.fromisoformat(d["params"]["time_generated"].replace("Z", "+00:00"))
        if made.tzinfo is None:
            made = made.replace(tzinfo=timezone.utc)
        return {
            "static_id": d["params"].get("static_id") or "",
            "made_at": made.timestamp(),
            "profile": str(d["aircraft"].get("internal_id") or ""),
            "o": d["origin"]["icao_code"], "d": d["destination"]["icao_code"],
            "callsign": d["atc"].get("callsign", ""), "route": d["general"].get("route", ""),
            "cruise_ft": int(float(d["general"].get("initial_altitude") or 0)),
            "block_hours": round(_hours(d["times"]["est_block"]), 3),
            "fuel_kg": kg(float(f["taxi"]) + float(f["enroute_burn"])),
            "ramp_fuel_kg": kg(f["plan_ramp"]), "cargo_kg": kg(w["cargo"]), "zfw_kg": kg(w["est_zfw"]),
            "url": f"{BRIEFING_BASE}/{d['params'].get('static_id') or ''}",
        }
    except (KeyError, TypeError, ValueError, AttributeError) as ex:
        raise RuntimeError(f"SimBrief's plan could not be read ({ex.__class__.__name__}: {ex})") from ex


def check_plan(plan: dict, o: str, d: str, profile: str, payload_kg: float,
               now: float, max_age_h: float = 24) -> tuple[str, int]:
    """("" or why the plan can't be used, kg of the leg's cargo it leaves behind)."""
    if (plan["o"], plan["d"]) != (o, d):
        return f"the SimBrief plan is for {plan['o']}-{plan['d']}, not {o}-{d}", 0
    if plan["profile"] != str(profile):
        return "the SimBrief plan is for another aircraft profile", 0
    age = (now - plan["made_at"]) / 3600
    if age > max_age_h:
        return f"the SimBrief plan is {age:.0f} hours old (at most {max_age_h:g}): plan this leg again", 0
    short = round(payload_kg - plan["cargo_kg"])
    if short < -CARGO_TOLERANCE_KG:
        return (f"the SimBrief plan carries {plan['cargo_kg'] / 1000:.1f} t, more than this leg's "
                f"{payload_kg / 1000:.1f} t: plan it again"), 0
    return "", short if short > CARGO_TOLERANCE_KG else 0
