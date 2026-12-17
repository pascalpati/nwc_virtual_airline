"""Smoke test for GraphClient — Task 2.1"""
import logging
import sys
sys.path.insert(0, ".")

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

from src.knowledge_graph.graph_client import GraphClient

gc = GraphClient.get()
print("Client:", gc)

# Read ping
rows = gc.query("RETURN 1 AS ping")
print("Read ping:", rows)

# Write then read back
gc.write("MERGE (t:TestNode {id: 'smoke'}) SET t.ok = true")
result = gc.query("MATCH (t:TestNode {id: 'smoke'}) RETURN t.ok AS ok")
print("Write+read:", result)

# Upsert helper
gc.upsert_node("Airport", {"icao": "EGNX"}, {"name": "East Midlands Airport", "is_hub": True})
result = gc.query("MATCH (a:Airport {icao: 'EGNX'}) RETURN a.name AS name, a.is_hub AS hub")
print("Upsert:", result)

# Node count
count = gc.node_count()
print("Total nodes in graph:", count)

# Cleanup
gc.write("MATCH (t:TestNode {id: 'smoke'}) DELETE t")
gc.write("MATCH (a:Airport {icao: 'EGNX'}) DELETE a")
print("Cleanup done.")
gc.close()
print("ALL TESTS PASSED")
