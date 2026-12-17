"""Clear all Flight nodes and reset ASSIGNED jobs back to AVAILABLE."""
import sys
sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()
from src.knowledge_graph.graph_client import GraphClient

gc = GraphClient.get()
# Reset ASSIGNED jobs back to AVAILABLE
gc.write("MATCH (cj:CargoJob {status:'ASSIGNED'}) SET cj.status='AVAILABLE'")
# Delete all Flight nodes and their relationships
gc.write("MATCH (f:Flight) DETACH DELETE f")
rows = gc.query("MATCH (cj:CargoJob {status:'AVAILABLE'}) RETURN count(cj) AS n")
print(f"Flights cleared. Available jobs ready: {rows[0]['n']}")
gc.close()
