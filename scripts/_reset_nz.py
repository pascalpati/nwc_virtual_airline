"""Clear NZ cargo jobs and all flights so they can be regenerated cleanly."""
import sys
sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()
from src.knowledge_graph.graph_client import GraphClient

gc = GraphClient.get()

# Reset any ASSIGNED jobs -> AVAILABLE, then remove all flights
gc.write("MATCH (cj:CargoJob {status:'ASSIGNED'}) SET cj.status = 'AVAILABLE'")
gc.write("MATCH (f:Flight) DETACH DELETE f")

# Delete only NZ-originating cargo jobs so global jobs survive
gc.write(
    "MATCH (cj:CargoJob)-[:ORIGINATES_AT]->(ap:Airport) "
    "WHERE ap.country_code = 'NZ' DETACH DELETE cj"
)

remaining = gc.query("MATCH (cj:CargoJob {status:'AVAILABLE'}) RETURN count(cj) AS n")
nz_left   = gc.query(
    "MATCH (cj:CargoJob)-[:ORIGINATES_AT]->(ap:Airport {country_code:'NZ'}) "
    "RETURN count(cj) AS n"
)
print(f"Flights cleared.")
print(f"Global available jobs remaining : {remaining[0]['n']}")
print(f"NZ jobs remaining               : {nz_left[0]['n']}  (should be 0)")
gc.close()
