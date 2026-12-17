import sys; sys.path.insert(0, '.')
from dotenv import load_dotenv; load_dotenv()
from src.knowledge_graph.graph_client import GraphClient

gc = GraphClient.get()

results = gc.query("""
MATCH (ac1:Aircraft {status: 'active'})-[:STATIONED_AT]->(o:Airport)
MATCH (j1:CargoJob {status: 'AVAILABLE'})-[:ORIGINATES_AT]->(o)
MATCH (j1)-[:DESTINED_FOR]->(d:Airport)
WHERE d.icao <> o.icao
WITH collect(DISTINCT {frm: o.icao, to: d.icao}) AS fwd_routes
UNWIND fwd_routes AS r
WITH r, fwd_routes
WHERE ANY(rev IN fwd_routes WHERE rev.frm = r.to AND rev.to = r.frm)
  AND r.frm < r.to
RETURN r.frm AS airport_a, r.to AS airport_b
ORDER BY airport_a, airport_b
""")

gc.close()

if results:
    print(f"Bidirectional route pairs: {len(results)}")
    for r in results:
        a = r["airport_a"]
        b = r["airport_b"]
        print(f"  {a} <-> {b}")
else:
    print("No bidirectional pairs found.")
