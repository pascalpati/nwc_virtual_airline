"""Build SimBrief dispatch params for LFBO->EIDW and show cargo conversion."""
import sys
sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()

from src.knowledge_graph.graph_client import GraphClient
from src.integrations.simbrief_client import build_dispatch_url, _plan_params, _lookup_route

gc = GraphClient.get()

acs = gc.query(
    "MATCH (ac:Aircraft)-[:STATIONED_AT]->(a:Airport {icao:$i}) "
    "WHERE ac.status='active' "
    "RETURN ac.name AS n, ac.max_cargo_weight_kg AS max, ac.simbrief_profile_id AS sb",
    {"i": "LFBO"},
)
jobs = gc.query(
    "MATCH (o:Airport {icao:$f})<-[:ORIGINATES_AT]-(j:CargoJob)"
    "-[:DESTINED_FOR]->(d:Airport {icao:$t}) "
    "WHERE j.status='AVAILABLE' "
    "RETURN sum(j.weight_kg) AS w, count(j) AS n",
    {"f": "LFBO", "t": "EIDW"},
)
print("Aircraft:", acs)
print("Jobs:", jobs)

total_w = float(jobs[0]["w"] or 0) if jobs else 0
max_kg = float(acs[0]["max"] or 0) if acs else 0
payload = int(min(total_w, max_kg)) if max_kg else int(total_w)
print(f"Total cargo jobs weight: {total_w:,.0f} kg")
print(f"Aircraft max payload:    {max_kg:,.0f} kg")
print(f"Clamped payload_kg:      {payload:,} kg")

name = acs[0]["n"]
url, ids = build_dispatch_url("LFBO", "EIDW", name, payload, gc)
print("IDs:", ids)
print("Dispatch URL:")
print(url)
print()
print("Parsed cargo query param:")
from urllib.parse import urlparse, parse_qs
q = parse_qs(urlparse(url).query)
print("  cargo =", q.get("cargo"))
print("  units =", q.get("units"))
print("  type  =", q.get("type"))
print()
print("Current code: cargo = round(payload_kg / 1000) =", round(payload / 1000))
print("If SimBrief interprets cargo as kg under units=KGS:")
print("  displayed cargo would be ~", round(payload / 1000), "kg  (BUG)")
print("If SimBrief wants exact kg:")
print("  should send cargo =", payload)
print("If SimBrief wants thousands-of-units (tonnes/klbs):")
print("  should send cargo =", f"{payload/1000:.3f}")

gc.close()
