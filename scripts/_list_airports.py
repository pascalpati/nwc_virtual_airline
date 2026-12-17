import sys; sys.path.insert(0, '.')
from dotenv import load_dotenv; load_dotenv()
from src.knowledge_graph.graph_client import GraphClient
gc = GraphClient.get()
rows = gc.query(
    "MATCH (ap:Airport) RETURN ap.icao AS icao, ap.name AS name, "
    "ap.country_code AS cc, ap.country AS country, ap.node_role AS role, "
    "ap.annual_cargo_tonnes AS act "
    "ORDER BY ap.country_code, ap.icao"
)
print(f"{'ICAO':<6} {'CC':<4} {'Role':<18} {'Ann.Cargo':>10}  Name")
print("-" * 75)
for r in rows:
    act = f"{r['act']:,.0f} t" if r['act'] else "?"
    print(f"{r['icao']:<6} {r['cc']:<4} {r['role']:<18} {act:>10}  {r['name']}")
print(f"\nTotal: {len(rows)} airports")
gc.close()
