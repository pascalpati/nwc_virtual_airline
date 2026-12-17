"""Delete every AVAILABLE CargoJob node — clean-slate for calculate-on-read migration."""
import sys; sys.path.insert(0, '.')
from dotenv import load_dotenv; load_dotenv()
from src.knowledge_graph.graph_client import GraphClient

gc = GraphClient.get()

before = gc.query("MATCH (j:CargoJob) WHERE j.status = 'AVAILABLE' RETURN count(j) AS n")[0]['n']
print(f"AVAILABLE jobs before purge: {before}")

gc.write("MATCH (j:CargoJob) WHERE j.status = 'AVAILABLE' DETACH DELETE j")

after = gc.query("MATCH (j:CargoJob) WHERE j.status = 'AVAILABLE' RETURN count(j) AS n")[0]['n']
print(f"AVAILABLE jobs after  purge: {after}")

remaining = gc.query(
    "MATCH (j:CargoJob) RETURN j.status AS status, count(j) AS n ORDER BY n DESC"
)
print("\nRemaining jobs by status:")
for r in remaining:
    print(f"  {r['status']:<15} {r['n']}")

gc.close()
