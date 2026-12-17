#!/usr/bin/env python3
"""
test_simbrief_interface.py — End-to-end smoke test for the SimBrief dispatch + record flow.

Usage:
    python scripts/test_simbrief_interface.py              # dispatch only (safe, no graph writes)
    python scripts/test_simbrief_interface.py --record     # dispatch + record (writes LANDED Flight to Neo4j)
    python scripts/test_simbrief_interface.py --base-url http://18.175.59.15  # target live EC2

Test matrix (three routes / three aircraft types):
  1. EGPH → LIRF  |  MD-11 GE EU1    |  EU–EU medium-haul   (fleet_id M11, MD11 profile)
  2. EGNX → EDDK  |  B77F EU 2       |  EU hub → EU short   (fleet_id T22, B77F profile)
  3. KDFW → KSFO  |  MD-11 US 1      |  US domestic         (fleet_id M26, MD11 profile)

Each case exercises:
  • GET /api/airports                — airport index is populated
  • GET /api/map                     — route cards returned with revenue / opex data
  • GET /api/simbrief/dispatch       — plan generated, briefing URL returned
  • GET /api/simbrief/record         — OFP fetched, LANDED Flight written (--record only)
"""
import sys
import argparse
import json
import webbrowser
import requests

# ── Defaults ──────────────────────────────────────────────────────────────────
DEFAULT_BASE = "http://localhost:80"

TEST_CASES = [
    {
        "label":         "EU–EU medium-haul (EGPH→LIRF, MD-11 GE EU1)",
        "orig":          "EGPH",
        "dest":          "LIRF",
        "aircraft_name": "MD-11 GE EU1",
        "cargo_kg":      66000,   # ~58 % of MD-11 structural max (114t)
    },
    {
        "label":         "EU hub → EU short (EGNX→EDDK, B77F EU 2)",
        "orig":          "EGNX",
        "dest":          "EDDK",
        "aircraft_name": "B77F EU 2",
        "cargo_kg":      80000,
    },
    {
        "label":         "US domestic (KDFW→KSFO, MD-11 US 1)",
        "orig":          "KDFW",
        "dest":          "KSFO",
        "aircraft_name": "MD-11 US 1",
        "cargo_kg":      60000,
    },
]

# ── Helpers ───────────────────────────────────────────────────────────────────

def ok(msg):   print(f"  [OK]   {msg}")
def fail(msg): print(f"  [FAIL] {msg}"); sys.exit(1)
def info(msg): print(f"  [INFO] {msg}")
def sep():     print("-" * 70)


def check_health(base: str) -> None:
    sep()
    print("STEP 1 — Health checks")

    r = requests.get(f"{base}/api/airports", timeout=15)
    if r.ok:
        count = len(r.json())
        ok(f"/api/airports returned {count} airports")
        if count == 0:
            fail("Airport list is empty — graph may not be seeded")
    else:
        fail(f"/api/airports → HTTP {r.status_code}: {r.text[:200]}")

    r = requests.get(f"{base}/api/map", timeout=20)
    if r.ok:
        routes = r.json().get("features", [])
        ok(f"/api/map returned {len(routes)} route features")
    else:
        fail(f"/api/map → HTTP {r.status_code}: {r.text[:200]}")


def run_dispatch(base: str, tc: dict) -> dict:
    """Call /api/simbrief/dispatch and return the response dict."""
    params = {
        "orig":          tc["orig"],
        "dest":          tc["dest"],
        "aircraft_name": tc["aircraft_name"],
        "cargo_kg":      tc["cargo_kg"],
    }
    r = requests.get(f"{base}/api/simbrief/dispatch", params=params, timeout=90)
    data = r.json()
    if not r.ok or data.get("error"):
        fail(f"dispatch failed ({r.status_code}): {data.get('error', data)}")
    return data


def run_record(base: str, tc: dict, static_id: str) -> dict:
    """Call /api/simbrief/record and return the response dict."""
    params = {
        "orig":          tc["orig"],
        "dest":          tc["dest"],
        "aircraft_name": tc["aircraft_name"],
        "static_id":     static_id,
    }
    r = requests.get(f"{base}/api/simbrief/record", params=params, timeout=30)
    data = r.json()
    if not r.ok or data.get("error"):
        fail(f"record failed ({r.status_code}): {data.get('error', data)}")
    return data


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="SimBrief interface smoke test")
    parser.add_argument("--base-url", default=DEFAULT_BASE,
                        help=f"Base URL of the Flask server (default: {DEFAULT_BASE})")
    parser.add_argument("--record", action="store_true",
                        help="Also call /api/simbrief/record after dispatch (writes to graph)")
    parser.add_argument("--case", type=int, default=None,
                        help="Run only test case N (1-based). Omit to run all.")
    args = parser.parse_args()

    base = args.base_url.rstrip("/")
    print(f"\nNWC SimBrief Interface Test  ->  {base}")
    print(f"    record mode: {'ON (graph writes enabled)' if args.record else 'OFF (dispatch only)'}\n")

    check_health(base)

    cases = TEST_CASES if args.case is None else [TEST_CASES[args.case - 1]]

    for i, tc in enumerate(cases, start=1):
        sep()
        print(f"CASE {i}/{len(cases)} — {tc['label']}")

        print(f"\n  Dispatching {tc['orig']} → {tc['dest']} / {tc['aircraft_name']} / {tc['cargo_kg']:,} kg…")
        data = run_dispatch(base, tc)
        ok(f"Plan generated:  {data['url']}")
        info(f"static_id        {data['static_id']}")
        info(f"fltnum           NWC{data['fltnum']}")
        info(f"callsign         {data['callsign']}")
        info(f"sb_profile_id    {data['simbrief_profile_id']}")

        webbrowser.open(data["url"])
        info("Briefing URL opened in default browser (or copy-paste from above).")

        if args.record:
            input("\n  Review the plan in SimBrief, then press ENTER to record the flight…\n  > ")
            print(f"  Recording flight…")
            rec = run_record(base, tc, data["static_id"])
            ok(f"Flight recorded: NWC{rec['flight_number']}")
            info(f"Jobs delivered:  {rec['jobs_delivered']}")
            info(f"Aircraft now at: {rec['destination']}")
            info(f"Block fuel:      {rec.get('block_fuel_kg', 'N/A')} kg")

    sep()
    print("\n[PASS] All tests passed.\n")


if __name__ == "__main__":
    main()
