"""
Sample flight plan request to SimBrief /v2/plan/generate.

Scope required: ofp  (already in SCOPES = "openid simbrief ofp offline_access")
Speed flags applied: maps=-1, notams=0, firnot=0

Usage:
    python scripts/_test_simbrief_generate.py
"""
import sys, json
sys.path.insert(0, ".")
from dotenv import load_dotenv; load_dotenv()

import requests
from src.integrations.navigraph_auth import NavigraphAuth
from src.integrations.simbrief_client import (
    PLAN_GENERATE_URL, BRIEFING_BASE, _SPEED_FLAGS, derive_identifiers
)
from src.knowledge_graph.graph_client import GraphClient

# ── 1. Pick a real route from Neo4j ──────────────────────────────────────────
gc = GraphClient.get()

ORIG = "EGNX"
DEST = "LTFJ"

ap_rows = gc.query(
    "MATCH (a:Airport) WHERE a.icao IN ['EGNX','LTFJ'] "
    "RETURN a.icao AS icao, a.airport_id AS aid"
)
ap_map = {r["icao"]: r["aid"] for r in ap_rows}

ac_rows = gc.query(
    "MATCH (ac:Aircraft)-[:STATIONED_AT]->(ap:Airport {icao:'EGNX'}) "
    "WHERE ac.status = 'active' "
    "RETURN ac.name AS name, ac.simbrief_profile_id AS sb, ac.fleet_id AS fid "
    "ORDER BY ac.max_cargo_weight_kg DESC LIMIT 1"
)
gc.close()

orig_id  = ap_map.get(ORIG)
dest_id  = ap_map.get(DEST)
aircraft = ac_rows[0] if ac_rows else None

if not orig_id:
    sys.exit(f"ERROR: {ORIG} has no airport_id in Neo4j")
if not dest_id:
    sys.exit(f"ERROR: {DEST} has no airport_id in Neo4j")
if not aircraft or not aircraft.get("sb"):
    sys.exit("ERROR: No aircraft with simbrief_profile_id stationed at EGNX")

sb_profile = aircraft["sb"]
ids        = derive_identifiers(orig_id, dest_id, aircraft["fid"])

print(f"\n{'='*60}")
print(f"  SimBrief /v2/plan/generate — sample request")
print(f"{'='*60}")
print(f"  Route       : {ORIG} → {DEST}")
print(f"  Aircraft    : {aircraft['name']}  (sb_profile={sb_profile})")
print(f"  Flight num  : NWC{ids['fltnum']}")
print(f"  Callsign    : {ids['callsign']}")
print(f"  static_id   : {ids['static_id']}")
print()

# ── 2. Get access token (ofp scope required) ──────────────────────────────────
print("  Getting Navigraph access token (ofp scope)...")
auth  = NavigraphAuth.from_secrets()
token = auth.get_access_token()
print(f"  Token obtained. Length={len(token)}")
print()

# ── 3. Build params ───────────────────────────────────────────────────────────
params = {
    "orig":      ORIG,
    "dest":      DEST,
    "type":      sb_profile,   # SimBrief custom aircraft profile ID
    "airline":   "NWC",
    "fltnum":    ids["fltnum"],
    "callsign":  ids["callsign"],
    "static_id": ids["static_id"],
    "cargo":     "25",          # tonnes
    "units":     "KGS",
    **_SPEED_FLAGS,             # maps=-1, notams=0, firnot=0
}
print("  Request params:")
for k, v in params.items():
    print(f"    {k:<12} = {v}")
print()

# ── 4. POST to plan/generate ──────────────────────────────────────────────────
print(f"  POST {PLAN_GENERATE_URL}")
headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
r = requests.post(PLAN_GENERATE_URL, data=params, headers=headers, timeout=90)

print(f"  HTTP {r.status_code}")
print()

if r.ok:
    briefing_url = f"{BRIEFING_BASE}/{ids['static_id']}"
    print(f"  ✅ Plan generated successfully!")
    print(f"  Briefing URL : {briefing_url}")
    try:
        data = r.json()
        print(f"  Response keys: {list(data.keys())}")
    except Exception:
        print(f"  Response body (first 300): {r.text[:300]}")
else:
    print(f"  ❌ Error: {r.text[:600]}")

print()
