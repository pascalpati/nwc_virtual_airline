"""Check LFBO->EIDW payload and what cargo value would be sent to SimBrief."""
import sys; sys.path.insert(0, '.')
from dotenv import load_dotenv; load_dotenv()
from src.knowledge_graph.graph_client import GraphClient
from src.tools.flight_calculator import haversine_nm

gc = GraphClient.get()
frm, to = 'LFBO', 'EIDW'

aps = gc.query(
    "MATCH (a:Airport) WHERE a.icao IN [$f,$t] "
    "RETURN a.icao AS icao, a.lat AS lat, a.lon AS lon, a.country_code AS cc",
    {"f": frm, "t": to}
)
ap = {a['icao']: a for a in aps}
o, d = ap[frm], ap[to]
dist = haversine_nm(o['lat'], o['lon'], d['lat'], d['lon'])
print(f"{frm}->{to}  {dist:.0f} nm  ({dist*1.852:.0f} km)")

ac = gc.query(
    "MATCH (ac:Aircraft)-[:STATIONED_AT]->(ap:Airport {icao:$i}) "
    "WHERE ac.status='active' "
    "RETURN ac.name AS name, ac.airframe_icao AS af, ac.max_cargo_weight_kg AS max_kg",
    {"i": frm}
)
print("Aircraft at origin:")
for a in ac:
    print(f"  {a['name']} ({a['af']}) max={a['max_kg']:,} kg")

jobs = gc.query(
    "MATCH (o:Airport {icao:$f})<-[:ORIGINATES_AT]-(j:CargoJob)"
    "-[:DESTINED_FOR]->(d:Airport {icao:$t}) "
    "WHERE j.status='AVAILABLE' "
    "RETURN j.cargo_type AS t, j.weight_kg AS w, j.rate_jitter AS jitter",
    {"f": frm, "t": to}
)
total = sum(float(j['w']) for j in jobs)
print(f"Jobs: {len(jobs)}  total weight: {total:,.0f} kg")
for j in jobs:
    print(f"  {j['t']:<22} {float(j['w']):>8,.0f} kg  jitter={j['jitter']}")

max_kg = ac[0]['max_kg'] if ac else 999999
payload = min(total, max_kg)
print(f"\nMap payload_kg (clamped): {payload:,.0f} kg")
print(f"SimBrief cargo param (current code cargo_kg/1000): {round(payload/1000)}")
print(f"If SimBrief treats cargo as kg: shows {round(payload/1000)} kg  <-- user report matches this")
print(f"If SimBrief treats cargo as tonnes: shows {round(payload/1000)*1000:,} kg")
print(f"Correct send if cargo is kg:   {round(payload)}")
print(f"Correct send if cargo is 1000kg units: {payload/1000:.3f}")

gc.close()
