"""
flight_tool.py — Graph write helpers for Flight nodes.

Used by the FlightPlanningAgent and the MCP server flight tools.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone, timedelta
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.knowledge_graph.graph_client import GraphClient

from src.knowledge_graph.schema import FlightNode, Labels
from src.knowledge_graph.relationships import (
    flight_departs_from,
    flight_arrives_at,
    flight_operated_by,
    flight_carries,
)
from src.tools.flight_calculator import haversine_nm

log = logging.getLogger(__name__)

# Approximate cruise speeds by airframe family (knots) for block-time estimation
CRUISE_SPEED_KT: dict[str, int] = {
    "MD11":  490,
    "B77L":  490,
    "B77F":  490,
    "B738":  450,
    "B738F": 450,
    "RJ1H":  410,
    "C208":  175,
    "C208F": 175,
    "DH8D":  270,
}
DEFAULT_CRUISE_KT = 430


def estimate_block_time_hrs(distance_nm: float, airframe_icao: str) -> float:
    """Rough block time = distance ÷ cruise speed + 0.5 h taxi/climb/descent."""
    speed = CRUISE_SPEED_KT.get(airframe_icao, DEFAULT_CRUISE_KT)
    return round(distance_nm / speed + 0.5, 2)


def create_flight(
    gc: "GraphClient",
    origin_icao:      str,
    dest_icao:        str,
    aircraft_name:    str,
    airframe_icao:    str,
    job_ids:          list[str],
    payload_kg:       float,
    origin_lat:       float,
    origin_lon:       float,
    dest_lat:         float,
    dest_lon:         float,
    scheduled_dep:    datetime,
    flight_number:    str | None = None,
) -> dict:
    """
    Create a Flight node in the graph and wire all relationships.

    Writes:
      - FlightNode
      - DEPARTS_FROM → origin Airport
      - ARRIVES_AT   → destination Airport
      - OPERATED_BY  → Aircraft
      - CARRIES      → each CargoJob (marks jobs ASSIGNED)

    Returns a dict with flight_id and key metrics.
    """
    flight_id    = str(uuid.uuid4())
    distance_nm  = haversine_nm(origin_lat, origin_lon, dest_lat, dest_lon)
    block_hrs    = estimate_block_time_hrs(distance_nm, airframe_icao)
    scheduled_arr = scheduled_dep + timedelta(hours=block_hrs)

    if not flight_number:
        suffix       = origin_icao[:2] + dest_icao[:2]
        flight_number = f"NWC{suffix}{scheduled_dep.strftime('%H%M')}"

    node = FlightNode(
        flight_id        = flight_id,
        flight_number    = flight_number,
        status           = "PLANNED",
        origin_icao      = origin_icao,
        destination_icao = dest_icao,
        scheduled_dep    = scheduled_dep.isoformat(),
        scheduled_arr    = scheduled_arr.isoformat(),
        distance_nm      = distance_nm,
        aircraft_name    = aircraft_name,
        payload_kg       = payload_kg,
    )
    gc.upsert_node(Labels.FLIGHT, {"flight_id": flight_id}, node.to_props())

    flight_departs_from(gc, flight_id, origin_icao)
    flight_arrives_at(gc, flight_id, dest_icao)
    flight_operated_by(gc, flight_id, aircraft_name)
    for job_id in job_ids:
        flight_carries(gc, flight_id, job_id)

    # Mark cargo jobs as ASSIGNED
    gc.write(
        "MATCH (cj:CargoJob) WHERE cj.job_id IN $ids "
        "SET cj.status = 'ASSIGNED', cj.assigned_flight_id = $fid",
        {"ids": job_ids, "fid": flight_id},
    )

    log.info("Flight %s created: %s→%s  %.0fnm  %.1fh  %s",
             flight_number, origin_icao, dest_icao, distance_nm, block_hrs, aircraft_name)

    return {
        "flight_id":     flight_id,
        "flight_number": flight_number,
        "distance_nm":   distance_nm,
        "block_hrs":     block_hrs,
        "scheduled_dep": scheduled_dep.isoformat(),
        "scheduled_arr": scheduled_arr.isoformat(),
        "payload_kg":    payload_kg,
        "job_count":     len(job_ids),
    }


def land_flight(gc: "GraphClient", flight_id: str) -> dict:
    """
    Mark a flight LANDED, deliver its cargo jobs, and move the aircraft
    to the destination airport.

    This is the key station-update step: after landing the aircraft's
    STATIONED_AT edge is replaced so the next planning cycle sees the
    aircraft at the correct location.
    """
    rows = gc.query(
        "MATCH (f:Flight {flight_id: $fid}) "
        "MATCH (f)-[:ARRIVES_AT]->(dest:Airport) "
        "RETURN f.aircraft_name AS aircraft_name, "
        "dest.icao AS dest_icao, f.status AS status",
        {"fid": flight_id},
    )
    if not rows:
        return {"success": False, "error": f"Flight {flight_id} not found"}

    row           = rows[0]
    aircraft_name = row["aircraft_name"]
    dest_icao     = row["dest_icao"]

    if row["status"] == "LANDED":
        return {"success": False, "error": f"Flight {flight_id} already landed"}

    now = datetime.now(timezone.utc).isoformat()

    # Mark flight LANDED
    gc.write(
        "MATCH (f:Flight {flight_id: $fid}) SET f.status='LANDED', f.actual_arr=$now",
        {"fid": flight_id, "now": now},
    )

    # Deliver all carried cargo jobs
    gc.write(
        "MATCH (f:Flight {flight_id: $fid})-[:CARRIES]->(cj:CargoJob) "
        "SET cj.status = 'DELIVERED'",
        {"fid": flight_id},
    )

    # Move aircraft: delete old STATIONED_AT, create new one at destination
    gc.write(
        "MATCH (ac:Aircraft {name: $name})-[old:STATIONED_AT]->() DELETE old",
        {"name": aircraft_name},
    )
    gc.write(
        "MATCH (ac:Aircraft {name: $name}), (ap:Airport {icao: $icao}) "
        "MERGE (ac)-[:STATIONED_AT]->(ap)",
        {"name": aircraft_name, "icao": dest_icao},
    )

    log.info("Flight %s landed — aircraft %s now at %s", flight_id, aircraft_name, dest_icao)
    return {"success": True, "aircraft_moved_to": dest_icao}
