#!/usr/bin/env python3
"""Verify payload utilisation is realistic across all live routes."""
import requests

resp = requests.get("http://routes.nwc.newwave-va.uk/api/map", timeout=60)
features = resp.json()["features"]

cargo_routes = [
    f["properties"] for f in features
    if f["properties"].get("payload_kg") is not None
]

print(f"Routes with cargo: {len(cargo_routes)}\n")
print(f"{'Route':<16} {'Aircraft':<6} {'Payload kg':>12} {'Max payload':>12} {'Util%':>7}")
print("-" * 60)

AIRCRAFT_MAX = {
    "B77L": 103564, "MD11": 91958, "B738": 23099,
    "RJ1H": 10564,  "C208": 1314,  "K100": 1325,
}

over100 = []
suspiciously_high = []

for p in sorted(cargo_routes, key=lambda x: x.get("payload_utilisation_pct", 0), reverse=True):
    route     = f"{p['from']}→{p['to']}"
    aircraft  = p.get("aircraft", "?")
    payload   = p.get("payload_kg", 0)
    util_pct  = p.get("payload_utilisation_pct", 0)
    max_cap   = AIRCRAFT_MAX.get(aircraft, "?")

    print(f"{route:<16} {aircraft:<6} {payload:>12,.0f} {str(max_cap):>12} {util_pct:>6.1f}%")

    if util_pct > 100:
        over100.append(route)
    if util_pct == 100.0 and isinstance(max_cap, int) and payload < max_cap * 0.99:
        suspiciously_high.append((route, aircraft, payload, max_cap, util_pct))

print()
if over100:
    print(f"❌ Routes reporting >100% utilisation: {over100}")
else:
    print("✅ No routes reporting >100% utilisation")

if suspiciously_high:
    print(f"⚠️  Routes showing exactly 100% but payload < capacity (old bug):")
    for r in suspiciously_high:
        print(f"   {r[0]} {r[1]}: {r[2]:,.0f} kg / {r[3]:,} kg")
else:
    print("✅ No routes showing false 100% (bug is fixed)")
