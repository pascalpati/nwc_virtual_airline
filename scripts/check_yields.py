#!/usr/bin/env python3
"""Verify region-pair yields are correct in freshly generated cargo jobs."""
import sys
sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()
from src.knowledge_graph.graph_client import GraphClient

gc = GraphClient.get()

print("=== US domestic jobs (should be ~$1.20-1.50/kg) ===")
rows = gc.query("""
MATCH (cj:CargoJob {status:'AVAILABLE'})-[:ORIGINATES_AT]->(o:Airport)
MATCH (cj)-[:DESTINED_FOR]->(d:Airport)
WHERE o.country_code = 'US' AND d.country_code = 'US'
  AND cj.cargo_type = 'general_freight'
RETURN o.icao AS origin, d.icao AS dest, cj.weight_kg AS w, cj.revenue_usd AS rev
ORDER BY rev DESC LIMIT 5
""")
for r in rows:
    yld = r['rev'] / r['w'] if r['w'] else 0
    print(f"  {r['origin']}->{r['dest']}  {r['w']:,.0f}kg  ${r['rev']:,.0f}  ${yld:.2f}/kg")

print()
print("=== Intra-EU jobs (should be ~$2.50-3.00/kg) ===")
rows2 = gc.query("""
MATCH (cj:CargoJob {status:'AVAILABLE'})-[:ORIGINATES_AT]->(o:Airport)
MATCH (cj)-[:DESTINED_FOR]->(d:Airport)
WHERE o.country_code IN ['GB','DE','DK','FR','NO','SE']
  AND d.country_code IN ['GB','DE','DK','FR','NO','SE']
  AND cj.cargo_type = 'general_freight'
RETURN o.icao AS origin, d.icao AS dest, cj.weight_kg AS w, cj.revenue_usd AS rev
ORDER BY rev DESC LIMIT 5
""")
for r in rows2:
    yld = r['rev'] / r['w'] if r['w'] else 0
    print(f"  {r['origin']}->{r['dest']}  {r['w']:,.0f}kg  ${r['rev']:,.0f}  ${yld:.2f}/kg")

print()
print("=== NZ domestic jobs (should be ~$2.00-2.50/kg) ===")
rows3 = gc.query("""
MATCH (cj:CargoJob {status:'AVAILABLE'})-[:ORIGINATES_AT]->(o:Airport)
MATCH (cj)-[:DESTINED_FOR]->(d:Airport)
WHERE o.country_code = 'NZ' AND d.country_code = 'NZ'
  AND cj.cargo_type = 'general_freight'
RETURN o.icao AS origin, d.icao AS dest, cj.weight_kg AS w, cj.revenue_usd AS rev
ORDER BY rev DESC LIMIT 5
""")
for r in rows3:
    yld = r['rev'] / r['w'] if r['w'] else 0
    print(f"  {r['origin']}->{r['dest']}  {r['w']:,.0f}kg  ${r['rev']:,.0f}  ${yld:.2f}/kg")

gc.close()
