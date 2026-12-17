"""Check EGNX airport properties as they appear in the active airports query."""
import sys
sys.path.insert(0, '.')
from dotenv import load_dotenv; load_dotenv()
from src.knowledge_graph.graph_client import GraphClient

gc = GraphClient.get()

# Replicate get_active_airports query for EGNX only
row = gc.query(
    "MATCH (ac:Aircraft {status:'active'})-[:STATIONED_AT]->(ap:Airport {icao:'EGNX'}) "
    "RETURN DISTINCT "
    "ap.icao AS icao, ap.name AS name, ap.region AS region, "
    "ap.country_code AS country_code, "
    "ap.lat AS lat, ap.lon AS lon, ap.node_role AS node_role, "
    "ap.cargo_demand_index AS cargo_demand_index, "
    "ap.annual_cargo_tonnes AS annual_cargo_tonnes, "
    "ap.typical_cargo_types AS typical_cargo_types, "
    "ap.cargo_terminal AS cargo_terminal, "
    "ap.dangerous_goods AS dangerous_goods, "
    "ap.cold_chain AS cold_chain"
)
if row:
    for k, v in row[0].items():
        print(f"  {k:30s} = {v!r}")
else:
    print("EGNX not found as active airport")

gc.close()
