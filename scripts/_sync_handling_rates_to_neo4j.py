"""
Push handling_rate_usd_per_kg from airports.json into Neo4j Airport nodes.
"""
import sys, json, pathlib
sys.path.insert(0, '.')
from dotenv import load_dotenv; load_dotenv()
from src.knowledge_graph.graph_client import GraphClient

data = json.loads(pathlib.Path("data/airports.json").read_text(encoding="utf-8"))
gc = GraphClient.get()

updated = 0
for ap in data["airports"]:
    rate = ap.get("handling_rate_usd_per_kg")
    if rate is None:
        print(f"  SKIP {ap['icao']} — no rate")
        continue
    gc.write(
        "MATCH (a:Airport {icao: $icao}) SET a.handling_rate_usd_per_kg = $rate",
        {"icao": ap["icao"], "rate": rate}
    )
    updated += 1

print(f"Updated {updated} Airport nodes with handling_rate_usd_per_kg.")

# Verify
rows = gc.query(
    "MATCH (a:Airport) WHERE a.handling_rate_usd_per_kg IS NOT NULL "
    "RETURN count(a) AS n"
)
print(f"Nodes with the field now: {rows[0]['n']}")
gc.close()
