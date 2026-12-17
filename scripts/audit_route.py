#!/usr/bin/env python3
"""Pull full opex breakdown for a specific route from the live API."""
import sys, requests

frm = sys.argv[1] if len(sys.argv) > 1 else "KSFO"
to  = sys.argv[2] if len(sys.argv) > 2 else "KBOS"

resp = requests.get("http://routes.nwc.newwave-va.uk/api/map", timeout=60)
features = resp.json()["features"]

for f in features:
    p = f["properties"]
    if p.get("from") == frm and p.get("to") == to:
        dist   = p.get("distance_nm")
        ac     = p.get("aircraft")
        jobs   = p.get("cargo_jobs")
        kg     = p.get("payload_kg")
        util   = p.get("payload_utilisation_pct")
        rev    = p.get("revenue")
        profit = p.get("profit")
        margin = p.get("margin_pct")

        print(f"\n{'='*55}")
        print(f"  {frm} → {to}   [{ac}]   {dist} nm")
        print(f"{'='*55}")
        print(f"  Cargo jobs      : {jobs}")
        print(f"  Payload         : {kg:,.0f} kg  ({util:.1f}% of capacity)")
        print(f"  Revenue         : ${rev:>12,.0f}")
        print(f"  Profit          : ${profit:>12,.0f}")
        print(f"  Margin          : {margin:.1f}%")
        print()
        print("  OpEx breakdown:")
        print(f"    Fuel          : ${p.get('opex_fuel'):>10,.0f}")
        print(f"    Crew          : ${p.get('opex_crew'):>10,.0f}")
        print(f"    Maintenance   : ${p.get('opex_maintenance'):>10,.0f}")
        print(f"    Landing       : ${p.get('opex_landing'):>10,.0f}")
        print(f"    Handling      : ${p.get('opex_handling'):>10,.0f}")
        print(f"    Insurance     : ${p.get('opex_insurance'):>10,.0f}")
        print(f"    ATC           : ${p.get('opex_atc'):>10,.0f}")
        print(f"    Positioning   : ${p.get('opex_positioning'):>10,.0f}")
        total_opex = (
            (p.get('opex_fuel') or 0) + (p.get('opex_crew') or 0) +
            (p.get('opex_maintenance') or 0) + (p.get('opex_landing') or 0) +
            (p.get('opex_handling') or 0) + (p.get('opex_insurance') or 0) +
            (p.get('opex_atc') or 0) + (p.get('opex_positioning') or 0)
        )
        print(f"    ─────────────────────────")
        print(f"    Total OpEx    : ${total_opex:>10,.0f}")
        print()

        # Reality check
        print("  Reality check:")
        if dist:
            yield_per_kg = rev / kg if kg else 0
            print(f"    Yield/kg      : ${yield_per_kg:.2f}")
            print(f"    Revenue/nm    : ${rev/dist:.0f}")
        break
else:
    print(f"Route {frm}→{to} not found in API response.")
