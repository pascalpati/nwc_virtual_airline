"""
seed_graph.py — Load airports.json, fleet.json and routes.json into the NWC Neo4j graph.

Idempotent: all writes use MERGE so re-running is safe.

Run:
    python scripts/seed_graph.py          # seeds everything
    python scripts/seed_graph.py --wipe   # clears graph first, then seeds

Output: node + relationship counts after seeding.
"""

from __future__ import annotations
import argparse
import json
import logging
import math
import sys
from pathlib import Path

# Allow running from repo root
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv
load_dotenv()

from src.knowledge_graph.graph_client import GraphClient
from src.knowledge_graph.schema import (
    AirlineNode, AirportNode, AircraftNode, Labels,
)
from src.knowledge_graph import relationships as R
from src.tools.routes import load_routes, route_pairs, infer_tier, route_payload_status

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")

DATA = Path(__file__).resolve().parents[1] / "data"

# The route network comes from data/routes.json (generated from a Newsky
# schedule export by scripts/import_newsky_schedules.py). Every enabled
# schedule becomes one directed CONNECTS edge; no routes are defined in code.


# ── Utilities ─────────────────────────────────────────────────────────────────

def haversine_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in nautical miles."""
    R_NM = 3440.065
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return round(2 * R_NM * math.asin(math.sqrt(a)), 1)


# ── Seeding functions ─────────────────────────────────────────────────────────

def seed_airline(gc: GraphClient) -> None:
    node = AirlineNode()
    gc.upsert_node(Labels.AIRLINE, {"icao": node.icao}, node.to_props())
    log.info("Airline node upserted: %s", node.icao)


def seed_airports(gc: GraphClient, airports: list[dict]) -> int:
    count = 0
    for raw in airports:
        node = AirportNode.from_json(raw)
        gc.upsert_node(Labels.AIRPORT, {"icao": node.icao}, node.to_props())
        count += 1
    log.info("Airports seeded: %d", count)
    return count


def seed_aircraft(gc: GraphClient, fleet: list[dict]) -> int:
    count = 0
    for raw in fleet:
        node = AircraftNode.from_json(raw)
        gc.upsert_node(Labels.AIRCRAFT, {"name": node.name}, node.to_props())
        count += 1
    log.info("Aircraft seeded: %d", count)
    return count


def seed_airline_relationships(gc: GraphClient, fleet: list[dict]) -> None:
    """Airline-[:HAS_HUB]->Airport and Airline-[:OPERATES]->Aircraft."""
    R.airline_has_hub(gc, "EGNX")
    log.info("HAS_HUB: NWC -> EGNX")

    ops = 0
    for raw in fleet:
        if raw.get("status") == "active":
            R.airline_operates_aircraft(gc, raw["name"])
            ops += 1
    log.info("OPERATES relationships: %d", ops)


def seed_stationed_at(gc: GraphClient, fleet: list[dict]) -> int:
    """Station each active aircraft at its fleet.json base.

    An aircraft that is already stationed somewhere keeps its live position
    (flights move it), so re-seeding never creates a second STATIONED_AT edge.
    Only aircraft with no station — new ones, or ones whose airport was
    removed by prune_removed() — are placed at their fleet.json base.
    """
    count = 0
    for raw in fleet:
        icao = raw.get("station_icao")
        if not icao or raw.get("status") != "active":
            continue
        placed = gc.query(
            "MATCH (ac:Aircraft {name:$n})-[:STATIONED_AT]->(ap:Airport) RETURN ap.icao AS icao",
            {"n": raw["name"]},
        )
        if placed:
            continue
        R.station_aircraft(gc, raw["name"], icao)
        count += 1
    log.info("STATIONED_AT relationships created: %d", count)
    return count


def prune_removed(gc: GraphClient, airports: list[dict], fleet: list[dict]) -> tuple[int, int]:
    """Make the graph match airports.json and fleet.json.

    Airports no longer in airports.json: their open cargo jobs are expired,
    then the airport node and its edges are deleted.
    Aircraft no longer in fleet.json: marked 'removed' and unstationed, so
    they drop out of every active-fleet query (history is kept).
    """
    keep_ap = [a["icao"] for a in airports]
    gc.write(
        "MATCH (j:CargoJob)-[:ORIGINATES_AT|DESTINED_FOR]->(ap:Airport) "
        "WHERE NOT ap.icao IN $keep AND j.status IN ['AVAILABLE', 'ASSIGNED'] "
        "SET j.status = 'EXPIRED'",
        {"keep": keep_ap},
    )
    gone_ap = gc.query(
        "MATCH (ap:Airport) WHERE NOT ap.icao IN $keep RETURN collect(ap.icao) AS icaos",
        {"keep": keep_ap},
    )[0]["icaos"]
    gc.write("MATCH (ap:Airport) WHERE NOT ap.icao IN $keep DETACH DELETE ap", {"keep": keep_ap})

    keep_ac = [a["name"] for a in fleet]
    gone_ac = gc.query(
        "MATCH (ac:Aircraft) WHERE NOT ac.name IN $keep AND ac.status <> 'removed' "
        "RETURN collect(ac.name) AS names",
        {"keep": keep_ac},
    )[0]["names"]
    gc.write(
        "MATCH (ac:Aircraft) WHERE NOT ac.name IN $keep "
        "SET ac.status = 'removed' "
        "WITH ac OPTIONAL MATCH (ac)-[s:STATIONED_AT]->() DELETE s",
        {"keep": keep_ac},
    )
    if gone_ap:
        log.info("Airports removed (not in airports.json): %s", " ".join(sorted(gone_ap)))
    if gone_ac:
        log.info("Aircraft marked removed (not in fleet.json): %s", ", ".join(sorted(gone_ac)))
    return len(gone_ap), len(gone_ac)


def seed_connects(gc: GraphClient, airport_map: dict[str, dict], fleet: list[dict]) -> int:
    """Sync CONNECTS edges with data/routes.json.

    One directed edge per scheduled airport pair, carrying the schedule's
    flight numbers, allowed airframes and block time, plus its payload-range
    status (full / payload_limited / uneconomic) and the best payload an
    allowed aircraft type can carry. Edges for routes that are no longer
    scheduled are deleted.
    """
    pairs = route_pairs(load_routes())
    missing = sorted({icao for pair in pairs for icao in pair if icao not in airport_map})
    if missing:
        raise SystemExit(f"routes.json uses airports missing from airports.json: {' '.join(missing)}")

    for (origin, dest), info in pairs.items():
        o, d = airport_map[origin], airport_map[dest]
        dist = haversine_nm(o["lat"], o["lon"], d["lat"], d["lon"])
        R.connect_airports(gc, origin, dest, dist, infer_tier(dist))
        pr = route_payload_status(dist, o, d, info["airframes"], fleet)
        if pr["status"] not in ("full", "payload_limited"):
            log.warning("Route %s->%s (%.0f nm) is %s for every allowed aircraft type "
                        "(flyable only as a backhaul toward home base)",
                        origin, dest, dist, pr["status"])
        gc.write(
            "MATCH (:Airport {icao:$o})-[r:CONNECTS]->(:Airport {icao:$d}) "
            "SET r.flight_numbers=$numbers, r.airframes=$airframes, "
            "r.duration_min=$duration, r.source='newsky_schedule', "
            "r.payload_status=$pstatus, r.max_payload_kg=$pmax",
            {"o": origin, "d": dest, "numbers": info["numbers"],
             "airframes": info["airframes"], "duration": info["duration_min"],
             "pstatus": pr["status"], "pmax": pr["max_payload_kg"]},
        )

    keep = [f"{o}>{d}" for o, d in pairs]
    stale = gc.query(
        "MATCH (o:Airport)-[r:CONNECTS]->(d:Airport) "
        "WHERE NOT (o.icao + '>' + d.icao) IN $keep RETURN count(r) AS n",
        {"keep": keep},
    )[0]["n"]
    gc.write(
        "MATCH (o:Airport)-[r:CONNECTS]->(d:Airport) "
        "WHERE NOT (o.icao + '>' + d.icao) IN $keep DELETE r",
        {"keep": keep},
    )
    log.info("CONNECTS edges synced from routes.json: %d (deleted %d no longer scheduled)",
             len(pairs), stale)
    return len(pairs)


# ── Main ──────────────────────────────────────────────────────────────────────

def main(wipe: bool = False) -> None:
    gc = GraphClient.get()

    if wipe:
        log.warning("Wiping all nodes and relationships...")
        gc.write("MATCH (n) DETACH DELETE n")
        log.info("Graph cleared.")

    # Load source files
    with open(DATA / "airports.json", encoding="utf-8") as f:
        airports_raw: list[dict] = json.load(f)["airports"]
    with open(DATA / "fleet.json", encoding="utf-8") as f:
        fleet_raw: list[dict] = json.load(f)["fleet"]

    airport_map = {ap["icao"]: ap for ap in airports_raw}

    # Seed nodes
    seed_airline(gc)
    n_airports  = seed_airports(gc, airports_raw)
    n_aircraft  = seed_aircraft(gc, fleet_raw)

    # Remove airports / aircraft that are no longer in the data files
    n_ap_removed, n_ac_removed = prune_removed(gc, airports_raw, fleet_raw)

    # Seed relationships
    seed_airline_relationships(gc, fleet_raw)
    n_stationed = seed_stationed_at(gc, fleet_raw)
    n_connects  = seed_connects(gc, airport_map, fleet_raw)

    # Final counts
    total_nodes = gc.query("MATCH (n) RETURN count(n) AS cnt")[0]["cnt"]
    total_rels  = gc.query("MATCH ()-[r]->() RETURN count(r) AS cnt")[0]["cnt"]

    print("\n=== Seed complete ===")
    print(f"  Airports seeded   : {n_airports}")
    print(f"  Aircraft seeded   : {n_aircraft}")
    print(f"  Airports removed  : {n_ap_removed}")
    print(f"  Aircraft removed  : {n_ac_removed}")
    print(f"  STATIONED_AT new  : {n_stationed}")
    print(f"  CONNECTS (routes) : {n_connects}")
    print(f"  Total nodes in DB : {total_nodes}")
    print(f"  Total rels in DB  : {total_rels}")

    gc.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed the NWC knowledge graph.")
    parser.add_argument("--wipe", action="store_true",
                        help="Delete all nodes/edges before seeding (full reload).")
    args = parser.parse_args()
    main(wipe=args.wipe)
