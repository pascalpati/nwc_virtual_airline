#!/usr/bin/env python3
"""Show cargo jobs on a route and break down per-job yields."""
import sys
sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()
from src.knowledge_graph.graph_client import GraphClient

origin_icao = sys.argv[1] if len(sys.argv) > 1 else "KSFO"
dest_icao   = sys.argv[2] if len(sys.argv) > 2 else "KLAX"

gc = GraphClient.get()
rows = gc.query("""
MATCH (cj:CargoJob {status:'AVAILABLE'})-[:ORIGINATES_AT]->(o:Airport {icao:$orig})
MATCH (cj)-[:DESTINED_FOR]->(d:Airport {icao:$dest})
RETURN cj.cargo_type AS type, cj.weight_kg AS w, cj.revenue_usd AS rev
ORDER BY cj.weight_kg DESC
""", {"orig": origin_icao, "dest": dest_icao})

print(f"\nJobs on {origin_icao}→{dest_icao}:")
total_w = total_r = 0
for r in rows:
    yld = r['rev'] / r['w'] if r['w'] else 0
    print(f"  {r['type']:20}  {r['w']:>10,.0f} kg  ${r['rev']:>10,.0f}  ${yld:.2f}/kg")
    total_w += r['w']
    total_r += r['rev']
if total_w:
    print(f"  {'TOTAL':20}  {total_w:>10,.0f} kg  ${total_r:>10,.0f}  ${total_r/total_w:.2f}/kg")

gc.close()

# Also show the MD-11 break-even analysis
print()
print("Break-even analysis for MD-11 on this route (293nm):")
opex = 22296
max_payload = 91958
print(f"  Route opex (fixed per flight):  ${opex:,.0f}")
print(f"  MD-11 max payload:              {max_payload:,.0f} kg")
for yield_pkg in [1.20, 1.80, 2.50, 3.28]:
    be_kg   = opex / yield_pkg
    be_pct  = be_kg / max_payload * 100
    print(f"  At ${yield_pkg:.2f}/kg yield → break-even at {be_kg:,.0f} kg ({be_pct:.0f}% load)")
