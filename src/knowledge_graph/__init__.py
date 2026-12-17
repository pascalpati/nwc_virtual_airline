"""
src/knowledge_graph
~~~~~~~~~~~~~~~~~~~
Neo4j AuraDB knowledge graph layer for New Wave Cargo.

Usage:
    from src.knowledge_graph import graph_client
    gc = graph_client.get()
    rows = gc.query("MATCH (a:Airport) RETURN a.icao AS icao")
"""

from src.knowledge_graph.graph_client import GraphClient
from src.knowledge_graph import schema, relationships

__all__ = ["GraphClient", "schema", "relationships"]
