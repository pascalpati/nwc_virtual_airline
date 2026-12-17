import sys
sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()
from src.knowledge_graph.graph_client import GraphClient

gc = GraphClient.get()
rows = gc.query(
    "MATCH (f:Flight)-[:DEPARTS_FROM]->(o:Airport), "
    "(f)-[:ARRIVES_AT]->(d:Airport), "
    "(f)-[:OPERATED_BY]->(ac:Aircraft) "
    "OPTIONAL MATCH (f)-[:CARRIES]->(cj:CargoJob) "
    "RETURN f.flight_number AS flt, o.icao AS org, d.icao AS dst, "
    "ac.name AS acft, f.distance_nm AS nm, f.payload_kg AS kg, "
    "f.status AS status, count(cj) AS jobs "
    "ORDER BY f.flight_number"
)
print("Flight              Origin  Dest  Aircraft                          nm     kg    jobs  status")
print("-" * 100)
for r in rows:
    print(
        f"{r['flt']:<20} {r['org']:<7} {r['dst']:<5} "
        f"{str(r['acft']):<33} {r['nm']:.0f}nm  {r['kg']:.0f}kg  "
        f"{r['jobs']}  {r['status']}"
    )
print(f"\nTotal: {len(rows)} flights")
gc.close()
