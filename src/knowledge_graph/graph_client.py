"""
graph_client.py — Neo4j AuraDB driver wrapper for New Wave Cargo.

Provides a singleton GraphClient with explicit read/write transactions,
structured result dicts, and context-manager support.

Usage:
    from src.knowledge_graph.graph_client import GraphClient

    gc = GraphClient.get()
    airports = gc.query("MATCH (a:Airport) RETURN a.icao AS icao, a.name AS name")

    gc.write(
        "MERGE (a:Airport {icao: $icao}) SET a.name = $name",
        {"icao": "EGNX", "name": "East Midlands Airport"}
    )
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from neo4j import GraphDatabase, Driver, exceptions as neo4j_exc
from src.config.secrets import secrets

log = logging.getLogger(__name__)


class GraphClient:
    """
    Singleton Neo4j AuraDB client.

    Use GraphClient.get() to obtain the shared instance.
    Use as a context manager for scoped connections:
        with GraphClient() as gc:
            gc.query(...)
    """

    _instance: "GraphClient | None" = None

    def __init__(self) -> None:
        self._driver: Driver | None = None

    # ── Singleton ─────────────────────────────────────────────────────────────
    @classmethod
    def get(cls) -> "GraphClient":
        """Return the shared connected instance, creating it if needed."""
        if cls._instance is None:
            cls._instance = cls()
            cls._instance.connect()
        return cls._instance

    # ── Connection ────────────────────────────────────────────────────────────
    def connect(self) -> None:
        """Open the driver and verify connectivity against AuraDB."""
        self._driver = GraphDatabase.driver(
            secrets.NEO4J_URI,
            auth=(secrets.NEO4J_USER, secrets.NEO4J_PASSWORD),
        )
        self._driver.verify_connectivity()
        log.info("Neo4j connected → %s (db: %s)", secrets.NEO4J_URI, secrets.NEO4J_DATABASE)

    def close(self) -> None:
        """Close the driver and clear the singleton so it can be re-created."""
        if self._driver:
            self._driver.close()
            self._driver = None
            log.info("Neo4j driver closed.")
        GraphClient._instance = None

    def verify(self) -> bool:
        """Health-check: returns True if AuraDB is reachable."""
        try:
            self._driver.verify_connectivity()
            return True
        except Exception as exc:
            log.warning("Neo4j health-check failed: %s", exc)
            return False

    # ── Read queries ──────────────────────────────────────────────────────────
    def query(self, cypher: str, params: dict | None = None) -> list[dict[str, Any]]:
        """
        Execute a read (MATCH / RETURN) Cypher query.
        Returns a list of record dicts.
        """
        params = params or {}
        with self._driver.session(database=secrets.NEO4J_DATABASE) as session:
            result = session.execute_read(self._run, cypher, params)
        return result

    # ── Write queries ─────────────────────────────────────────────────────────
    def write(self, cypher: str, params: dict | None = None) -> list[dict[str, Any]]:
        """
        Execute a write (CREATE / MERGE / SET / DELETE) Cypher query.
        Runs inside an explicit write transaction.
        Returns a list of record dicts (may be empty for void writes).
        """
        params = params or {}
        with self._driver.session(database=secrets.NEO4J_DATABASE) as session:
            result = session.execute_write(self._run, cypher, params)
        return result

    def write_many(self, statements: list[tuple[str, dict]]) -> None:
        """
        Execute multiple write statements in a single transaction.
        statements: list of (cypher, params) tuples.
        """
        def _tx(tx):
            for cypher, params in statements:
                tx.run(cypher, params)

        with self._driver.session(database=secrets.NEO4J_DATABASE) as session:
            session.execute_write(_tx)

    # ── Convenience helpers ───────────────────────────────────────────────────
    def upsert_node(self, label: str, match_props: dict, set_props: dict) -> None:
        """
        MERGE a node by match_props then SET all set_props.
        Example:
            gc.upsert_node("Airport", {"icao": "EGNX"}, {"name": "East Midlands"})
        """
        match_clause = ", ".join(f"{k}: ${k}" for k in match_props)
        set_clause   = ", ".join(f"n.{k} = $set_{k}" for k in set_props)
        params = {**match_props, **{f"set_{k}": v for k, v in set_props.items()}}
        self.write(f"MERGE (n:{label} {{{match_clause}}}) SET {set_clause}", params)

    def node_count(self, label: str | None = None) -> int:
        """Return count of nodes, optionally filtered by label."""
        cypher = f"MATCH (n{':`' + label + '`' if label else ''}) RETURN count(n) AS c"
        return self.query(cypher)[0]["c"]

    # ── Internal ──────────────────────────────────────────────────────────────
    @staticmethod
    def _run(tx, cypher: str, params: dict) -> list[dict[str, Any]]:
        result = tx.run(cypher, params)
        return [record.data() for record in result]

    # ── Context manager ───────────────────────────────────────────────────────
    def __enter__(self) -> "GraphClient":
        if not self._driver:
            self.connect()
        return self

    def __exit__(self, *_) -> None:
        self.close()

    def __repr__(self) -> str:
        state = "connected" if self._driver else "disconnected"
        return f"<GraphClient {state} → {secrets.NEO4J_URI}>"
