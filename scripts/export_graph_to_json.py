"""
export_graph_to_json.py — Daily snapshot: pull Airport + Aircraft nodes from
Neo4j and write them to data/airports.json and data/fleet.json.

Field names match src/knowledge_graph/schema.py exactly.
Run:
    python scripts/export_graph_to_json.py
"""

from __future__ import annotations
import json, sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dotenv import load_dotenv
load_dotenv()

from src.knowledge_graph.graph_client import GraphClient

DATA = Path(__file__).resolve().parents[1] / "data"


# ── Extract from graph ────────────────────────────────────────────────────────


# ── Step 2: Extract from graph ────────────────────────────────────────────────
def extract_airports(gc: GraphClient) -> list[dict]:
    return gc.query(
        "MATCH (ap:Airport) "
        "RETURN ap.icao AS icao, ap.name AS name, ap.city AS city, "
        "ap.country AS country, ap.country_code AS country_code, "
        "ap.region AS region, ap.lat AS lat, ap.lon AS lon, "
        "ap.timezone AS timezone, ap.utc_offset_hrs AS utc_offset_hrs, "
        "ap.node_role AS node_role, ap.is_hub AS is_hub, "
        "ap.cargo_terminal AS cargo_terminal, ap.customs_h24 AS customs_h24, "
        "ap.cold_chain AS cold_chain, ap.dangerous_goods AS dangerous_goods, "
        "ap.max_acft_code AS max_acft_code, ap.customs_union AS customs_union, "
        "ap.operating_hours AS operating_hours, "
        "ap.annual_cargo_tonnes AS annual_cargo_tonnes, "
        "ap.cargo_demand_index AS cargo_demand_index, "
        "ap.typical_cargo_types AS typical_cargo_types, "
        "ap.slots AS slots, ap.ground_handler AS ground_handler, "
        "ap.notes AS notes "
        "ORDER BY ap.icao"
    )


def extract_fleet(gc: GraphClient) -> list[dict]:
    rows = gc.query(
        "MATCH (ac:Aircraft) "
        "OPTIONAL MATCH (ac)-[:STATIONED_AT]->(ap:Airport) "
        "RETURN ac.name AS name, ac.status AS status, "
        "ac.airframe_icao AS airframe_icao, ac.airframe_name AS airframe_name, "
        "ac.leased_since AS leased_since, ac.newsky_id AS newsky_id, "
        "ac.newsky_code AS newsky_code, "
        "ac.simbrief_profile_id AS simbrief_profile_id, "
        "ac.oew_kg AS oew_kg, ac.mzfw_kg AS mzfw_kg, "
        "ac.mtow_kg AS mtow_kg, ac.mlw_kg AS mlw_kg, "
        "ac.max_cargo_volume_m3 AS max_cargo_volume_m3, "
        "ac.max_cargo_weight_kg AS max_cargo_weight_kg, "
        "ac.range_nm AS range_nm, ac.fuel_burn_kg_hr AS fuel_burn_kg_hr, "
        "ac.wear_pct AS wear_pct, "
        "ac.maintenance_status AS maintenance_status, "
        "ac.hours_since_maintenance AS hours_since_maintenance, "
        "ac.lifetime_flights AS lifetime_flights, "
        "ac.completed_flights AS completed_flights, "
        "ac.flight_hours AS flight_hours, "
        "ac.last_flight AS last_flight, "
        "ap.icao AS station_icao "
        "ORDER BY ac.name"
    )
    return [dict(r) for r in rows]


# ── Step 3: Write new JSON files ──────────────────────────────────────────────
def write_airports_json(airports: list[dict]) -> None:
    ts = datetime.now(timezone.utc).isoformat()
    payload = {
        "source":     "neo4j_graph",
        "schema":     "src/knowledge_graph/schema.py::AirportNode",
        "exported_at": ts,
        "count":      len(airports),
        "airports":   airports,
    }
    (DATA / "airports.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"  airports.json  — {len(airports)} airports")


def write_fleet_json(fleet: list[dict]) -> None:
    ts = datetime.now(timezone.utc).isoformat()
    payload = {
        "source":     "neo4j_graph",
        "schema":     "src/knowledge_graph/schema.py::AircraftNode",
        "exported_at": ts,
        "count":      len(fleet),
        "fleet":      fleet,
    }
    (DATA / "fleet.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"  fleet.json     — {len(fleet)} aircraft")

# ── Main ──────────────────────────────────────────────────────────────────────
def main() -> None:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    print(f"\nExporting graph → data/  [{ts}]")

    gc = GraphClient.get()
    airports = extract_airports(gc)
    fleet    = extract_fleet(gc)
    gc.close()

    write_airports_json(airports)
    write_fleet_json(fleet)

    print("✅ Done.\n")


if __name__ == "__main__":
    main()
