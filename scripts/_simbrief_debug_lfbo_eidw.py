"""Debug SimBrief cargo weight issue for LFBO->EIDW."""
import sys; sys.path.insert(0, '.')
from dotenv import load_dotenv; load_dotenv()
from src.knowledge_graph.graph_client import GraphClient
from src.integrations.simbrief_client import _plan_params, _lookup_route

gc = GraphClient.get()

# 1. Check cargo available
jobs = gc.query(
    "MATCH (o:Airport {icao:$f})<-[:ORIGINATES_AT]-(j:CargoJob)"
    "-[:DESTINED_FOR]->(d:Airport {icao:$t}) "
    "WHERE j.status = 'AVAILABLE' "
    "RETURN sum(j.weight_kg) AS w, count(j) AS n",
    {'f': 'LFBO', 't': 'EIDW'}
)
total_kg = float(jobs[0]['w'] or 0) if jobs else 0
num_jobs = int(jobs[0]['n'] or 0) if jobs else 0
print(f"LFBO->EIDW: {num_jobs} AVAILABLE jobs, total weight = {total_kg:,.0f} kg")

# 2. Check aircraft
acs = gc.query(
    "MATCH (ac:Aircraft)-[:STATIONED_AT]->(a:Airport {icao:$i}) "
    "WHERE ac.status='active' "
    "RETURN ac.name AS n, ac.max_cargo_weight_kg AS max_kg",
    {'i': 'LFBO'}
)
if acs:
    max_kg = float(acs[0]['max_kg'] or 0)
    ac_name = acs[0]['n']
    print(f"Aircraft: {ac_name}, max_payload = {max_kg:,.0f} kg")
else:
    max_kg = 0
    ac_name = 'NONE'
    print("No aircraft stationed at LFBO!")

# 3. What cargo_kg would be sent
payload_kg = int(min(total_kg, max_kg)) if max_kg else int(total_kg)
print(f"Clamped payload_kg sent to SimBrief: {payload_kg:,} kg")

# 4. Show what _plan_params produces
if acs:
    sb, ids = _lookup_route('LFBO', 'EIDW', ac_name, gc)
    params = _plan_params('LFBO', 'EIDW', sb, ids, payload_kg)
    print()
    print("SimBrief params sent:")
    for k in ('cargo', 'manualpayload', 'units', 'pax'):
        print(f"  {k} = {params.get(k)}")
    print()
    print("Interpretation:")
    cargo_val = float(params['cargo'])
    print(f"  cargo param value: {cargo_val}")
    print(f"  If SimBrief treats as thousands-of-kg: {cargo_val * 1000:,.0f} kg on OFP")
    print(f"  If SimBrief treats as raw kg:          {cargo_val:,.0f} kg on OFP  <-- BUG!")
    print(f"  User reported:                         86 kg on OFP")

gc.close()
