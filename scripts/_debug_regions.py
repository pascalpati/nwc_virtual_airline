"""Check what get_regional_airports returns for key airports."""
import sys
sys.path.insert(0, '.')
from dotenv import load_dotenv; load_dotenv()
from src.knowledge_graph.graph_client import GraphClient

gc = GraphClient.get()

for icao in ["EGNX", "ZSPD", "RJTT", "VHHH"]:
    row = gc.query(
        "MATCH (a:Airport {icao:$i}) RETURN a.region AS region, a.node_role AS role",
        {"i": icao}
    )
    if not row:
        print(f"{icao}: NOT FOUND")
        continue
    region = row[0]["region"]
    role   = row[0]["role"]
    dests  = gc.query(
        "MATCH (d:Airport) WHERE d.region = $r AND d.icao <> $i RETURN d.icao AS icao",
        {"r": region, "i": icao}
    )
    print(f"{icao} ({role}) region={region!r:20s} -> {len(dests)} regional airports: {[d['icao'] for d in dests]}")

print()
# Now check EGNX job weights in the DB
jobs = gc.query(
    "MATCH (o:Airport {icao:'EGNX'})<-[:ORIGINATES_AT]-(j:CargoJob)-[:DESTINED_FOR]->(d:Airport) "
    "WHERE j.status='AVAILABLE' "
    "RETURN d.icao AS dest, j.cargo_type AS ct, j.weight_kg AS wt ORDER BY d.icao"
)
print(f"EGNX current AVAILABLE jobs ({len(jobs)}):")
for j in jobs:
    print(f"  -> {j['dest']:6s}  {j['ct']:20s}  {j['wt']:>8,.0f} kg")

gc.close()
