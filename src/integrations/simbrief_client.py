"""
simbrief_client.py — SimBrief Dispatch URL builder, plan generator, and OFP fetcher.

Key rule enforced here:
  The SimBrief `type` parameter is ALWAYS set to the aircraft's
  `simbrief_profile_id` (e.g. "81536_1716573676531"), never to a
  generic ICAO type code like "MD11".  This ensures SimBrief loads
  the correct custom airframe profile (weights, performance, livery).

Public API
----------
  generate_plan(orig, dest, aircraft_name, cargo_kg, gc, auth) -> (url, ids)
      POST to https://api.simbrief.com/v2/plan/generate (requires 'ofp' scope).
      Returns a briefing URL for the already-generated plan.

  build_dispatch_url(orig, dest, aircraft_name, cargo_kg, gc) -> (url, ids)
      Build a SimBrief Dispatch form URL (manual generate — used for validation).

  fetch_ofp(static_id, auth) -> dict
      Fetch a saved OFP from the SimBrief V2 API by static_id.
      Falls back to /latest if the static_id is not found.

  derive_identifiers(orig_id, dest_id, fleet_id) -> dict
      Pure helper: compute fltnum / callsign / static_id strings.

  route_ids(orig, dest, fleet_entry, airport_ids) -> (sb_profile_id, ids)
  generate_plan_for(orig, dest, sb, ids, cargo_kg, auth) -> (url, ids)
  dispatch_url_for(orig, dest, sb, ids, cargo_kg) -> (url, ids)
      The same, without Neo4j: the IDs come from data/fleet.json and
      data/airports.json (used by the dispatch board).

Cargo weights (the bug that was fixed here, see the LFBO->EIDW debug
scripts): SimBrief once received cargo in thousands (round(kg / 1000)) and
the OFP showed ~192 kg of freight. Under units=KGS every weight parameter is
in raw kilograms. Freighter profiles may also keep a default passenger load,
so pax=0 and manualpayload=<cargo> are always sent. Never change one of
these three without re-checking an OFP.
"""
from __future__ import annotations

import urllib.parse
import requests

DISPATCH_BASE    = "https://dispatch.simbrief.com/options/custom"
BRIEFING_BASE    = "https://dispatch.simbrief.com/briefing"
PLAN_GENERATE_URL = "https://api.simbrief.com/v2/plan/generate"
FLIGHTPLANS_BASE = "https://api.simbrief.com/v2/flightplans"
AIRLINE = "NWC"

# Speed-optimisation flags applied to every generated plan (dispatch URL + generate).
# maps=-1   disables flight-map rendering — biggest time saver.
# notams=0  omits all NOTAMs (airport + FIR) from the briefing package.
# firnot=0  omits FIR NOTAMs only (airport NOTAMs kept); redundant with notams=0
#           but kept as an explicit belt-and-braces guard.
_SPEED_FLAGS = {
    "maps":   "-1",
    "notams": "0",
    "firnot": "0",
}


def derive_identifiers(orig_id: int, dest_id: int, fleet_id: str) -> dict:
    """Return fltnum, callsign, static_id derived from the new ID system."""
    fltnum    = f"{orig_id:02d}{dest_id:02d}"
    callsign  = f"{AIRLINE}{fleet_id}"
    static_id = f"{AIRLINE}-{fleet_id}-{fltnum}"
    return {"fltnum": fltnum, "callsign": callsign, "static_id": static_id}


def _lookup_route(orig_icao: str, dest_icao: str, aircraft_name: str, gc) -> tuple[str, dict]:
    """
    Query Neo4j for airport_id / fleet_id / simbrief_profile_id.

    Returns (sb_profile_id, identifiers_dict).
    Raises ValueError if any required property is missing.
    """
    orig_row = gc.query(
        "MATCH (a:Airport {icao:$icao}) RETURN a.airport_id AS id",
        {"icao": orig_icao},
    )
    dest_row = gc.query(
        "MATCH (a:Airport {icao:$icao}) RETURN a.airport_id AS id",
        {"icao": dest_icao},
    )
    ac_row = gc.query(
        "MATCH (a:Aircraft {name:$name}) "
        "RETURN a.fleet_id AS fleet_id, a.simbrief_profile_id AS sb",
        {"name": aircraft_name},
    )

    if not orig_row or orig_row[0]["id"] is None:
        raise ValueError(f"Airport {orig_icao} has no airport_id in Neo4j")
    if not dest_row or dest_row[0]["id"] is None:
        raise ValueError(f"Airport {dest_icao} has no airport_id in Neo4j")
    if not ac_row or not ac_row[0].get("sb"):
        raise ValueError(f"Aircraft '{aircraft_name}' has no simbrief_profile_id in Neo4j")

    fleet_id = ac_row[0]["fleet_id"]
    sb       = ac_row[0]["sb"]
    ids      = derive_identifiers(orig_row[0]["id"], dest_row[0]["id"], fleet_id)
    return sb, ids


def route_ids(orig_icao: str, dest_icao: str, fleet_entry: dict,
              airport_ids: dict[str, int]) -> tuple[str, dict]:
    """IDs for a leg from the JSON data: (sb_profile_id, identifiers).

    fleet_entry is the aircraft's data/fleet.json entry; airport_ids maps
    ICAO -> airport_id from data/airports.json. Raises ValueError when a
    piece is missing (the same rule as the Neo4j lookup).
    """
    sb = fleet_entry.get("simbrief_profile_id")
    fleet_id = fleet_entry.get("fleet_id")
    name = fleet_entry.get("name", "?")
    if not sb:
        raise ValueError(f"Aircraft '{name}' has no simbrief_profile_id")
    if not fleet_id:
        raise ValueError(f"Aircraft '{name}' has no fleet_id")
    for icao in (orig_icao, dest_icao):
        if airport_ids.get(icao) is None:
            raise ValueError(f"Airport {icao} has no airport_id")
    return sb, derive_identifiers(airport_ids[orig_icao], airport_ids[dest_icao], fleet_id)


def _plan_params(orig_icao: str, dest_icao: str, sb: str, ids: dict, cargo_kg: int) -> dict:
    """Return the core parameter dict shared by dispatch URL and plan/generate.

    SimBrief weight params (cargo / manualpayload / manualzfw) under units=KGS
    are specified in **raw kilograms** (not thousands).  The original API docs
    stated "thousands of pounds" but SimBrief now follows the selected unit
    system for all weight parameters.

    Freighter custom airframes often retain a default pax load — without pax=0
    and manualpayload, SimBrief can leave only a few hundred kg of freight.
    """
    cargo_val = str(max(0, int(cargo_kg)))
    return {
        "orig":           orig_icao,
        "dest":           dest_icao,
        "type":           sb,           # always the profile ID, never a generic ICAO type
        "airline":        AIRLINE,
        "fltnum":         ids["fltnum"],
        "callsign":       ids["callsign"],
        "static_id":      ids["static_id"],
        "units":          "KGS",
        "pax":            "0",          # freighter — no passengers
        "cargo":          cargo_val,    # freight in kg (raw, not thousands)
        "manualpayload":  cargo_val,    # force total payload = cargo (ignore airframe pax defaults)
        **_SPEED_FLAGS,
    }


def generate_plan(
    orig_icao: str,
    dest_icao: str,
    aircraft_name: str,
    cargo_kg: int,
    gc,
    auth,
) -> tuple[str, dict]:
    """
    Generate a flight plan via the SimBrief v2 /plan/generate API.

    Requires a Navigraph Bearer token with the 'ofp' scope.
    Parameters maps=-1 / notams=0 / firnot=0 are set automatically for speed.

    Returns (briefing_url, identifiers_dict) where briefing_url opens the
    already-generated plan — no manual dispatch-form step required.

    Raises ValueError if Neo4j is missing required properties.
    Raises RuntimeError on SimBrief API errors.
    """
    sb, ids = _lookup_route(orig_icao, dest_icao, aircraft_name, gc)
    return generate_plan_for(orig_icao, dest_icao, sb, ids, cargo_kg, auth)


def generate_plan_for(orig_icao: str, dest_icao: str, sb: str, ids: dict,
                      cargo_kg: int, auth) -> tuple[str, dict]:
    """generate_plan() with the IDs already known (see route_ids())."""
    params  = _plan_params(orig_icao, dest_icao, sb, ids, cargo_kg)

    token   = auth.get_access_token()
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}

    r = requests.post(PLAN_GENERATE_URL, data=params, headers=headers, timeout=90)
    if not r.ok:
        raise RuntimeError(
            f"SimBrief plan/generate error {r.status_code}: {r.text[:400]}"
        )

    briefing_url = f"{BRIEFING_BASE}/{ids['static_id']}"
    return briefing_url, {**ids, "simbrief_profile_id": sb}


def build_dispatch_url(
    orig_icao: str,
    dest_icao: str,
    aircraft_name: str,
    cargo_kg: int,
    gc,
) -> tuple[str, dict]:
    """
    Build a SimBrief Dispatch form URL (manual-generate flow).

    Used internally for static_id validation in the record endpoint.
    Returns (url, identifiers_dict).
    """
    sb, ids = _lookup_route(orig_icao, dest_icao, aircraft_name, gc)
    return dispatch_url_for(orig_icao, dest_icao, sb, ids, cargo_kg)


def dispatch_url_for(orig_icao: str, dest_icao: str, sb: str, ids: dict,
                     cargo_kg: int) -> tuple[str, dict]:
    """SimBrief's dispatch form, pre-filled; the user clicks Generate there
    while signed in to SimBrief. Needs no Navigraph token."""
    params  = {**_plan_params(orig_icao, dest_icao, sb, ids, cargo_kg), "etops": "0"}
    url     = DISPATCH_BASE + "?" + urllib.parse.urlencode(params)
    return url, {**ids, "simbrief_profile_id": sb}


def fetch_ofp(static_id: str, auth) -> dict:
    """
    Fetch a saved OFP from the SimBrief V2 API.
    Tries GET /v2/flightplans/{static_id} first; falls back to /latest.

    `auth` must be a NavigraphAuth instance.
    Returns the parsed JSON dict.
    Raises RuntimeError on HTTP errors.
    """
    token   = auth.get_access_token()
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}

    r = requests.get(f"{FLIGHTPLANS_BASE}/{static_id}", headers=headers, timeout=30)
    if r.status_code == 404:
        r = requests.get(f"{FLIGHTPLANS_BASE}/latest", headers=headers, timeout=30)

    if not r.ok:
        raise RuntimeError(f"SimBrief API error {r.status_code}: {r.text[:300]}")

    return r.json()
