#!/usr/bin/env python3
"""
Wipe all AVAILABLE cargo jobs from Neo4j and generate a fresh cycle.

Run after economic corrections to ensure job weights and revenues
reflect the new WEIGHT_RANGES and calculate_revenue() caps.
"""
import sys
sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()

from src.knowledge_graph.graph_client import GraphClient
from src.tools.cargo_job_tool import run_cycle

gc = GraphClient.get()

# 1. Count and delete AVAILABLE jobs (leave ASSIGNED / COMPLETED intact)
before = gc.query("MATCH (j:CargoJob {status: 'AVAILABLE'}) RETURN count(j) AS cnt")[0]["cnt"]
print(f"AVAILABLE jobs before wipe: {before}")

gc.write("MATCH (j:CargoJob {status: 'AVAILABLE'}) DETACH DELETE j")

after = gc.query("MATCH (j:CargoJob {status: 'AVAILABLE'}) RETURN count(j) AS cnt")[0]["cnt"]
print(f"AVAILABLE jobs after wipe:  {after}")

gc.close()

# 2. Run a fresh cargo generation cycle (uses corrected weight ranges)
print("\nRunning fresh cargo cycle ...")
run_cycle(GraphClient.get())

# 3. Verify
gc2 = GraphClient.get()
new_count = gc2.query("MATCH (j:CargoJob {status: 'AVAILABLE'}) RETURN count(j) AS cnt")[0]["cnt"]
print(f"New AVAILABLE jobs generated: {new_count}")

# Sample check
samples = gc2.query(
    "MATCH (o:Airport)<-[:ORIGINATES_AT]-(j:CargoJob {status:'AVAILABLE'}) "
    "RETURN o.icao AS origin, j.cargo_type AS type, j.weight_kg AS wt, j.revenue_usd AS rev "
    "ORDER BY j.weight_kg DESC LIMIT 5"
)
print("\nTop 5 heaviest new jobs:")
for s in samples:
    print(f"  {s['origin']}  {s['type']:20} {s['wt']:>10,.0f} kg  ${s['rev']:>10,.0f}")

gc2.close()
print("\nDone. Hard-refresh the map to see updated routes and economics.")
