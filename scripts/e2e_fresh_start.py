#!/usr/bin/env python3
"""
E2E fresh-start verification.
1. Wipe all CargoJob + Flight nodes from Neo4j
2. Run a fresh cargo generation cycle
3. Print a sample of jobs by region to confirm yields are correct
"""
import sys
sys.path.insert(0, ".")
from dotenv import load_dotenv; load_dotenv()

from src.knowledge_graph.graph_client import GraphClient
from src.tools.cargo_job_tool import run_cycle

# ── Step 1: Count before ──────────────────────────────────────────────────────
gc = GraphClient.get()
jobs_before    = gc.query("MATCH (j:CargoJob) RETURN count(j) AS n")[0]["n"]
flights_before = gc.query("MATCH (f:Flight)   RETURN count(f) AS n")[0]["n"]
print(f"Before wipe: {jobs_before} cargo jobs,  {flights_before} flights")

# ── Step 2: Wipe ──────────────────────────────────────────────────────────────
gc.write("MATCH (j:CargoJob) DETACH DELETE j")
gc.write("MATCH (f:Flight)   DETACH DELETE f")
print("All cargo jobs and flights deleted.")
gc.close()

# ── Step 3: Fresh cargo cycle ─────────────────────────────────────────────────
print("\nRunning fresh cargo cycle …")
gc2 = GraphClient.get()
summary = run_cycle(gc2)
gc2.close()
print(f"Cycle done: {summary.get('jobs_created')} jobs created, "
      f"{summary.get('expired', 0)} expired, {summary.get('surges', 0)} surges")

# ── Step 4: Sample verification by region ────────────────────────────────────
gc3 = GraphClient.get()
rows = gc3.query(
    "MATCH (o:Airport)<-[:ORIGINATES_AT]-(j:CargoJob {status:'AVAILABLE'})"
    "-[:DESTINED_FOR]->(d:Airport) "
    "RETURN o.region AS region, o.country_code AS occ, d.country_code AS dcc, "
    "j.cargo_type AS type, j.weight_kg AS wt, j.revenue_usd AS rev "
    "ORDER BY o.region, j.revenue_usd DESC"
)

# Summarise by region
from collections import defaultdict
by_region = defaultdict(list)
for r in rows:
    by_region[r["region"]].append(r)

print(f"\n{'Region':<20} {'Jobs':>5}  {'Sample type':<20}  {'Yield/kg':>8}  {'Route'}")
print("-" * 75)
for region in sorted(by_region):
    jobs = by_region[region]
    # pick first general_freight job for clean yield comparison
    sample = next((j for j in jobs if j["type"] == "general_freight"), jobs[0])
    yld = sample["rev"] / sample["wt"] if sample["wt"] else 0
    route = f"{sample['occ']}→{sample['dcc']}"
    print(f"{region:<20} {len(jobs):>5}  {sample['type']:<20}  ${yld:>7.2f}  {route}")

gc3.close()
print("\nDone. Hard-refresh the map to see the fresh job pool.")
