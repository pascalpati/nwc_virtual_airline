"""
constraints.py — Apply Neo4j uniqueness constraints and indexes to AuraDB.

Run ONCE after the graph database is created (or after a full wipe).
Safe to re-run: all statements use IF NOT EXISTS.

Usage:
    python -m src.knowledge_graph.constraints
    # or from code:
    from src.knowledge_graph.constraints import apply_all
    apply_all()
"""

from __future__ import annotations
import logging
from src.knowledge_graph.graph_client import GraphClient
from src.knowledge_graph.schema import Labels

log = logging.getLogger(__name__)
L = Labels

# ── Constraint definitions ────────────────────────────────────────────────────
# Each tuple: (constraint_name, label, property)
# Uniqueness constraint also creates a backing index automatically.

UNIQUENESS_CONSTRAINTS: list[tuple[str, str, str]] = [
    ("uc_airline_icao",            L.AIRLINE,            "icao"),
    ("uc_airport_icao",            L.AIRPORT,            "icao"),
    ("uc_aircraft_name",           L.AIRCRAFT,           "name"),
    ("uc_cargo_job_id",            L.CARGO_JOB,          "job_id"),
    ("uc_flight_id",               L.FLIGHT,             "flight_id"),
    ("uc_ofp_id",                  L.OFP,                "ofp_id"),
    ("uc_weather_report_id",       L.WEATHER_REPORT,     "report_id"),
    ("uc_maintenance_event_id",    L.MAINTENANCE_EVENT,  "event_id"),
    ("uc_crew_member_id",          L.CREW_MEMBER,        "crew_id"),
]

# Additional non-unique indexes for common query patterns
RANGE_INDEXES: list[tuple[str, str, str]] = [
    # (index_name, label, property)
    ("idx_airport_node_role",         L.AIRPORT,           "node_role"),
    ("idx_airport_cargo_demand",      L.AIRPORT,           "cargo_demand_index"),
    ("idx_airport_customs_union",     L.AIRPORT,           "customs_union"),
    ("idx_aircraft_airframe_icao",    L.AIRCRAFT,          "airframe_icao"),
    ("idx_aircraft_status",           L.AIRCRAFT,          "status"),
    ("idx_cargo_job_status",          L.CARGO_JOB,         "status"),
    ("idx_cargo_job_expires_at",      L.CARGO_JOB,         "expires_at"),
    ("idx_flight_status",             L.FLIGHT,            "status"),
    ("idx_flight_scheduled_dep",      L.FLIGHT,            "scheduled_dep"),
    ("idx_weather_report_icao",       L.WEATHER_REPORT,    "icao"),
    ("idx_weather_report_recorded_at",L.WEATHER_REPORT,    "recorded_at"),
    ("idx_maintenance_status",        L.MAINTENANCE_EVENT, "status"),
    ("idx_maintenance_aircraft_name", L.MAINTENANCE_EVENT, "aircraft_name"),
    ("idx_crew_role",                 L.CREW_MEMBER,       "role"),
]


# ── Application functions ─────────────────────────────────────────────────────

def apply_constraints(gc: GraphClient) -> int:
    """Create all uniqueness constraints. Returns count of statements executed."""
    count = 0
    for name, label, prop in UNIQUENESS_CONSTRAINTS:
        cypher = (
            f"CREATE CONSTRAINT {name} IF NOT EXISTS "
            f"FOR (n:{label}) REQUIRE n.{prop} IS UNIQUE"
        )
        gc.write(cypher)
        log.info("Constraint applied: %s", name)
        count += 1
    return count


def apply_indexes(gc: GraphClient) -> int:
    """Create all range indexes. Returns count of statements executed."""
    count = 0
    for name, label, prop in RANGE_INDEXES:
        cypher = (
            f"CREATE INDEX {name} IF NOT EXISTS "
            f"FOR (n:{label}) ON (n.{prop})"
        )
        gc.write(cypher)
        log.info("Index applied: %s", name)
        count += 1
    return count


def apply_all(gc: GraphClient | None = None) -> dict:
    """Apply constraints + indexes. Creates its own GraphClient if none given."""
    close_after = gc is None
    if gc is None:
        gc = GraphClient.get()

    c = apply_constraints(gc)
    i = apply_indexes(gc)

    if close_after:
        gc.close()

    result = {"constraints_applied": c, "indexes_applied": i}
    log.info("Graph schema ready: %s", result)
    return result


# ── CLI entry point ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    summary = apply_all()
    print(f"Done — {summary['constraints_applied']} constraints, "
          f"{summary['indexes_applied']} indexes applied.")
