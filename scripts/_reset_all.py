"""Wipe all Flight and CargoJob nodes from the graph cleanly."""
import sys; sys.path.insert(0, ".")
from dotenv import load_dotenv; load_dotenv()
from src.knowledge_graph.graph_client import GraphClient

gc = GraphClient.get()
gc.write("MATCH (f:Flight) DETACH DELETE f")
gc.write("MATCH (cj:CargoJob) DETACH DELETE cj")
f = gc.query("MATCH (f:Flight) RETURN count(f) AS n")[0]["n"]
j = gc.query("MATCH (cj:CargoJob) RETURN count(cj) AS n")[0]["n"]
print(f"Flights remaining  : {f}")
print(f"CargoJobs remaining: {j}")
gc.close()
print("Graph reset complete — ready for fresh run.")
