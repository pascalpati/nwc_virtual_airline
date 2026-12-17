"""Inspect SimBrief cargo conversion for LFBO->EIDW."""
import sys
from urllib.parse import urlparse, parse_qs
sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()

from src.knowledge_graph.graph_client import GraphClient
from src.integrations.simbrief_client import build_dispatch_url

gc = GraphClient.get()

acs = gc.query(
    "MATCH (ac:Aircraft)-[:STATIONED_AT]->(a:Airport {icao:$i}) "
    "WHERE ac.status='active' "
    "RETURN ac.name AS n, ac.max_cargo_weight_kg AS max_kg, "
    "ac.simbrief_profile_id AS sb, ac.airframe_icao AS af, "
    "ac.oew_kg AS oew, ac.mtow_kg AS mtow, ac.mzfw_kg AS mzfw",
    {"i": "LFBO"},
)
print("Aircraft props:")
for a in acs:
    for k, v in a.items():
        print(f"  {k}: {v}")

jobs = gc.query(
    "MATCH (o:Airport {icao:$f})<-[:ORIGINATES_AT]-(j:CargoJob)"
    "-[:DESTINED_FOR]->(d:Airport {icao:$t}) "
    "WHERE j.status='AVAILABLE' "
    "RETURN j.cargo_type AS t, j.weight_kg AS w "
    "ORDER BY j.weight_kg DESC",
    {"f": "LFBO", "t": "EIDW"},
)
total = sum(float(j["w"]) for j in jobs)
print(f"\nJobs ({len(jobs)}), total={total:,.0f} kg")
for j in jobs:
    print(f"  {j['t']:<22} {float(j['w']):>10,.0f} kg")

max_kg = float(acs[0]["max_kg"] or 0)
payload = int(min(total, max_kg))
print(f"\nClamped payload: {payload:,} kg")

url, ids = build_dispatch_url("LFBO", "EIDW", acs[0]["n"], payload, gc)
q = parse_qs(urlparse(url).query)
print("Dispatch params of interest:")
for k in ("cargo", "units", "type", "pax", "payload", "manualzfw", "orig", "dest"):
    print(f"  {k}={q.get(k)}")
print("\nFull URL:\n", url)

# Show interpretation
sent = float(q.get("cargo", ["0"])[0])
print(f"\nSent cargo value: {sent}")
print(f"If thousands-of-kg:  {sent*1000:,.0f} kg on OFP")
print(f"If raw kg:           {sent:,.0f} kg on OFP")
print(f"User reported:       192 kg")

gc.close()
