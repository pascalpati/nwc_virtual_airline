"""Debug why so few routes show on the map."""
import sys; sys.path.insert(0, '.')
from dotenv import load_dotenv; load_dotenv()
from src.knowledge_graph.graph_client import GraphClient

gc = GraphClient.get()

# 1. How many active aircraft and where?
aircraft = gc.query(
    "MATCH (ac:Aircraft {status:'active'})-[:STATIONED_AT]->(ap:Airport) "
    "RETURN ap.icao AS icao, ac.airframe_icao AS airframe, ac.name AS name"
)
print(f"Active aircraft at {len(set(r['icao'] for r in aircraft))} airports:")
for r in aircraft:
    print(f"  {r['icao']}  {r['airframe']}  {r['name']}")

# 2. How many AVAILABLE jobs and which origins?
job_origins = gc.query(
    "MATCH (j:CargoJob {status:'AVAILABLE'})-[:ORIGINATES_AT]->(o:Airport) "
    "RETURN o.icao AS icao, count(j) AS n ORDER BY n DESC"
)
print(f"\nAVAILABLE jobs by origin airport ({sum(r['n'] for r in job_origins)} total):")
for r in job_origins:
    print(f"  {r['icao']:<8} {r['n']} jobs")

# 3. Dynamic routes as discover_routes sees them
routes = gc.query(
    "MATCH (ac:Aircraft {status:'active'})-[:STATIONED_AT]->(o:Airport) "
    "MATCH (j:CargoJob)-[:ORIGINATES_AT]->(o) "
    "WHERE j.status IN ['AVAILABLE','ASSIGNED'] "
    "MATCH (j)-[:DESTINED_FOR]->(d:Airport) "
    "WHERE d.icao <> o.icao "
    "RETURN DISTINCT o.icao AS frm, d.icao AS to "
    "ORDER BY frm, to"
)
print(f"\nDiscover_routes would return {len(routes)} routes:")
for r in routes:
    print(f"  {r['frm']} -> {r['to']}")

gc.close()
