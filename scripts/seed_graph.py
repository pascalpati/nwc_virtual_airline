"""
seed_graph.py — Load airports.json and fleet.json into the NWC Neo4j knowledge graph.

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

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")

DATA = Path(__file__).resolve().parents[1] / "data"

# ── NZ static postal / trunk routes ──────────────────────────────────────────
# These are the ONLY pre-defined CONNECTS edges in the graph.
# All other routes are discovered dynamically by the map API from actual cargo
# flows (stationed aircraft + active CargoJob nodes).
#
# NZ routes are pre-defined because they are contractual postal obligations,
# not demand-driven: the aircraft types and frequency are fixed by contract
# regardless of daily cargo volumes.
#
# (origin_icao, dest_icao, tier)  — distance_nm calculated at seed time.
# All entries are bidirectional: two CONNECTS edges are written per pair.

NZ_ROUTES: list[tuple[str, str, str]] = [
    # Trunk — RJ100 inter-island (Tier 2)
    ("NZAA", "NZWN",  "regional"),
    ("NZAA", "NZCH",  "regional"),
    ("NZAA", "NZQN",  "regional"),
    ("NZWN", "NZCH",  "regional"),
    ("NZWN", "NZQN",  "regional"),
    ("NZCH", "NZQN",  "regional"),
    # North Island feeder / postal — C208F (Tier 3)
    ("NZAA", "NZWR",  "feeder"),
    ("NZAA", "NZRO",  "feeder"),
    ("NZAA", "NZGS",  "feeder"),
    # South Island STOL postal — Kodiak (Tier 3)
    ("NZQN", "NZTL",  "stol"),
    ("NZQN", "NZMF",  "stol"),
    ("NZQN", "NZMJ",  "stol"),
    ("NZCH", "NZWS",  "stol"),
    ("NZCH", "NZTL",  "stol"),
]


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
    count = 0
    for raw in fleet:
        icao = raw.get("station_icao")
        if icao and raw.get("status") == "active":
            R.station_aircraft(gc, raw["name"], icao)
            count += 1
    log.info("STATIONED_AT relationships: %d", count)
    return count


def seed_connects(gc: GraphClient, airport_map: dict[str, dict]) -> int:
    """Write NZ static postal/trunk CONNECTS edges only.

    All other routes are derived dynamically by the map API from actual
    cargo flows — no pre-defined edges needed outside New Zealand.
    """
    count = 0
    missing = []
    for origin, dest, tier in NZ_ROUTES:
        if origin not in airport_map or dest not in airport_map:
            missing.append((origin, dest))
            continue
        o, d = airport_map[origin], airport_map[dest]
        dist = haversine_nm(o["lat"], o["lon"], d["lat"], d["lon"])
        # Bidirectional
        R.connect_airports(gc, origin, dest, dist, tier)
        R.connect_airports(gc, dest, origin, dist, tier)
        count += 2

    if missing:
        log.warning("Skipped NZ routes (airport not in DB): %s", missing)
    log.info("NZ CONNECTS edges written: %d", count)
    return count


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

    # Seed relationships
    seed_airline_relationships(gc, fleet_raw)
    n_stationed = seed_stationed_at(gc, fleet_raw)
    n_connects  = seed_connects(gc, airport_map)

    # Final counts
    total_nodes = gc.query("MATCH (n) RETURN count(n) AS cnt")[0]["cnt"]
    total_rels  = gc.query("MATCH ()-[r]->() RETURN count(r) AS cnt")[0]["cnt"]

    print("\n=== Seed complete ===")
    print(f"  Airports seeded   : {n_airports}")
    print(f"  Aircraft seeded   : {n_aircraft}")
    print(f"  STATIONED_AT edges: {n_stationed}")
    print(f"  CONNECTS edges    : {n_connects}")
    print(f"  Total nodes in DB : {total_nodes}")
    print(f"  Total rels in DB  : {total_rels}")

    gc.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed the NWC knowledge graph.")
    parser.add_argument("--wipe", action="store_true",
                        help="Delete all nodes/edges before seeding (full reload).")
    args = parser.parse_args()
    main(wipe=args.wipe)
