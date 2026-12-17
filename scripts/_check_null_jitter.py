"""Check for jobs with null rate_jitter or demand_index."""
import sys; sys.path.insert(0, '.')
from dotenv import load_dotenv; load_dotenv()
from src.knowledge_graph.graph_client import GraphClient

gc = GraphClient.get()

null_jobs = gc.query(
    "MATCH (j:CargoJob {status:'AVAILABLE'}) "
    "WHERE j.rate_jitter IS NULL OR j.demand_index IS NULL "
    "RETURN j.cargo_type AS t, j.weight_kg AS w, j.rate_jitter AS jitter, "
    "j.demand_index AS di, j.created_at AS created "
    "ORDER BY j.created_at DESC LIMIT 30"
)
total = gc.query("MATCH (j:CargoJob {status:'AVAILABLE'}) RETURN count(j) AS n")[0]['n']

print(f"Total AVAILABLE jobs: {total}")
print(f"Jobs with NULL jitter or demand_index: {len(null_jobs)}")
if null_jobs:
    print()
    for r in null_jobs:
        w = float(r['w']) if r['w'] else 0
        print(f"  {r['t']:<25} w={w:>8,.0f}  jitter={r['jitter']}  di={r['di']}  created={str(r['created'])[:19]}")

gc.close()
