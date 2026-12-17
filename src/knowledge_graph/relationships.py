"""
relationships.py — NWC Knowledge Graph edge helpers.

Each function issues a single MERGE statement that creates the relationship
if it does not already exist, and optionally sets properties on it.

All functions accept a GraphClient instance and return the raw result list
from gc.write() so callers can inspect the outcome if needed.

Usage:
    from src.knowledge_graph.relationships import (
        station_aircraft, connect_airports, assign_crew
    )
    station_aircraft(gc, aircraft_name="MD-11 GE EU1", icao="EGNX")
"""

from __future__ import annotations
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from src.knowledge_graph.graph_client import GraphClient

from src.knowledge_graph.schema import Labels, RelTypes

L = Labels
R = RelTypes


# ── Airline ───────────────────────────────────────────────────────────────────

def airline_operates_aircraft(gc: "GraphClient", aircraft_name: str) -> list:
    """(Airline NWC)-[:OPERATES]->(Aircraft {name})"""
    return gc.write(
        f"MATCH (a:{L.AIRLINE} {{icao:'NWC'}}), (ac:{L.AIRCRAFT} {{name:$n}}) "
        f"MERGE (a)-[:{R.OPERATES}]->(ac)",
        {"n": aircraft_name},
    )


def airline_has_hub(gc: "GraphClient", icao: str) -> list:
    """(Airline NWC)-[:HAS_HUB]->(Airport {icao})"""
    return gc.write(
        f"MATCH (a:{L.AIRLINE} {{icao:'NWC'}}), (ap:{L.AIRPORT} {{icao:$icao}}) "
        f"MERGE (a)-[:{R.HAS_HUB}]->(ap)",
        {"icao": icao},
    )


# ── Aircraft ──────────────────────────────────────────────────────────────────

def station_aircraft(
    gc: "GraphClient",
    aircraft_name: str,
    icao: str,
    since: Optional[str] = None,
) -> list:
    """(Aircraft)-[:STATIONED_AT {since?}]->(Airport)"""
    props = f"{{since:$since}}" if since else "{}"
    return gc.write(
        f"MATCH (ac:{L.AIRCRAFT} {{name:$n}}), (ap:{L.AIRPORT} {{icao:$icao}}) "
        f"MERGE (ac)-[r:{R.STATIONED_AT}]->(ap) "
        f"SET r += {props}",
        {"n": aircraft_name, "icao": icao, "since": since},
    )


def aircraft_requires_maintenance(
    gc: "GraphClient",
    aircraft_name: str,
    event_id: str,
) -> list:
    """(Aircraft)-[:REQUIRES_MAINTENANCE]->(MaintenanceEvent)"""
    return gc.write(
        f"MATCH (ac:{L.AIRCRAFT} {{name:$n}}), (me:{L.MAINTENANCE_EVENT} {{event_id:$eid}}) "
        f"MERGE (ac)-[:{R.REQUIRES_MAINTENANCE}]->(me)",
        {"n": aircraft_name, "eid": event_id},
    )


# ── Airport ───────────────────────────────────────────────────────────────────

def connect_airports(
    gc: "GraphClient",
    origin_icao: str,
    dest_icao: str,
    distance_nm: float,
    tier: str,
) -> list:
    """(Airport origin)-[:CONNECTS {distance_nm, tier}]->(Airport dest)

    tier: intercontinental | regional | feeder | stol
    Creates a directed edge; call twice for bidirectional routes.
    """
    return gc.write(
        f"MATCH (o:{L.AIRPORT} {{icao:$o}}), (d:{L.AIRPORT} {{icao:$d}}) "
        f"MERGE (o)-[r:{R.CONNECTS}]->(d) "
        f"SET r.distance_nm=$dist, r.tier=$tier",
        {"o": origin_icao, "d": dest_icao, "dist": distance_nm, "tier": tier},
    )


def airport_has_weather(
    gc: "GraphClient",
    icao: str,
    report_id: str,
) -> list:
    """(Airport)-[:HAS_WEATHER]->(WeatherReport)

    Replaces the previous edge by deleting old HAS_WEATHER edges first so
    each airport always has exactly one current weather node linked.
    """
    return gc.write(
        f"MATCH (ap:{L.AIRPORT} {{icao:$icao}}) "
        f"OPTIONAL MATCH (ap)-[old:{R.HAS_WEATHER}]->() DELETE old "
        f"WITH ap "
        f"MATCH (wr:{L.WEATHER_REPORT} {{report_id:$rid}}) "
        f"MERGE (ap)-[:{R.HAS_WEATHER}]->(wr)",
        {"icao": icao, "rid": report_id},
    )


# ── Flight ────────────────────────────────────────────────────────────────────

def flight_departs_from(gc: "GraphClient", flight_id: str, icao: str) -> list:
    """(Flight)-[:DEPARTS_FROM]->(Airport)"""
    return gc.write(
        f"MATCH (f:{L.FLIGHT} {{flight_id:$fid}}), (ap:{L.AIRPORT} {{icao:$icao}}) "
        f"MERGE (f)-[:{R.DEPARTS_FROM}]->(ap)",
        {"fid": flight_id, "icao": icao},
    )


def flight_arrives_at(gc: "GraphClient", flight_id: str, icao: str) -> list:
    """(Flight)-[:ARRIVES_AT]->(Airport)"""
    return gc.write(
        f"MATCH (f:{L.FLIGHT} {{flight_id:$fid}}), (ap:{L.AIRPORT} {{icao:$icao}}) "
        f"MERGE (f)-[:{R.ARRIVES_AT}]->(ap)",
        {"fid": flight_id, "icao": icao},
    )


def flight_operated_by(gc: "GraphClient", flight_id: str, aircraft_name: str) -> list:
    """(Flight)-[:OPERATED_BY]->(Aircraft)"""
    return gc.write(
        f"MATCH (f:{L.FLIGHT} {{flight_id:$fid}}), (ac:{L.AIRCRAFT} {{name:$name}}) "
        f"MERGE (f)-[:{R.OPERATED_BY}]->(ac)",
        {"fid": flight_id, "name": aircraft_name},
    )


def flight_carries(gc: "GraphClient", flight_id: str, job_id: str) -> list:
    """(Flight)-[:CARRIES]->(CargoJob)"""
    return gc.write(
        f"MATCH (f:{L.FLIGHT} {{flight_id:$fid}}), (cj:{L.CARGO_JOB} {{job_id:$jid}}) "
        f"MERGE (f)-[:{R.CARRIES}]->(cj)",
        {"fid": flight_id, "jid": job_id},
    )


def flight_has_ofp(gc: "GraphClient", flight_id: str, ofp_id: str) -> list:
    """(Flight)-[:HAS_OFP]->(OFP)"""
    return gc.write(
        f"MATCH (f:{L.FLIGHT} {{flight_id:$fid}}), (o:{L.OFP} {{ofp_id:$oid}}) "
        f"MERGE (f)-[:{R.HAS_OFP}]->(o)",
        {"fid": flight_id, "oid": ofp_id},
    )




# ── CargoJob ──────────────────────────────────────────────────────────────────

def cargo_originates_at(gc: "GraphClient", job_id: str, icao: str) -> list:
    """(CargoJob)-[:ORIGINATES_AT]->(Airport)"""
    return gc.write(
        f"MATCH (cj:{L.CARGO_JOB} {{job_id:$jid}}) "
        f"MATCH (ap:{L.AIRPORT} {{icao:$icao}}) "
        f"MERGE (cj)-[:{R.ORIGINATES_AT}]->(ap)",
        {"jid": job_id, "icao": icao},
    )


def cargo_destined_for(gc: "GraphClient", job_id: str, icao: str) -> list:
    """(CargoJob)-[:DESTINED_FOR]->(Airport)"""
    return gc.write(
        f"MATCH (cj:{L.CARGO_JOB} {{job_id:$jid}}) "
        f"MATCH (ap:{L.AIRPORT} {{icao:$icao}}) "
        f"MERGE (cj)-[:{R.DESTINED_FOR}]->(ap)",
        {"jid": job_id, "icao": icao},
    )


# ── CrewMember ────────────────────────────────────────────────────────────────

def crew_based_at(gc: "GraphClient", crew_id: str, icao: str) -> list:
    """(CrewMember)-[:BASED_AT]->(Airport)"""
    return gc.write(
        f"MATCH (cm:{L.CREW_MEMBER} {{crew_id:$cid}}), (ap:{L.AIRPORT} {{icao:$icao}}) "
        f"MERGE (cm)-[:{R.BASED_AT}]->(ap)",
        {"cid": crew_id, "icao": icao},
    )


def crew_qualified_for(
    gc: "GraphClient",
    crew_id: str,
    airframe_icao: str,
) -> list:
    """(CrewMember)-[:QUALIFIED_FOR]->(Aircraft)  matched by airframe_icao.

    Links a crew member to ALL aircraft of that airframe type (e.g. all MD11s).
    """
    return gc.write(
        f"MATCH (cm:{L.CREW_MEMBER} {{crew_id:$cid}}), "
        f"(ac:{L.AIRCRAFT} {{airframe_icao:$af}}) "
        f"MERGE (cm)-[:{R.QUALIFIED_FOR}]->(ac)",
        {"cid": crew_id, "af": airframe_icao},
    )


def assign_crew(gc: "GraphClient", crew_id: str, flight_id: str) -> list:
    """(CrewMember)-[:ASSIGNED_TO]->(Flight)"""
    return gc.write(
        f"MATCH (cm:{L.CREW_MEMBER} {{crew_id:$cid}}), "
        f"(f:{L.FLIGHT} {{flight_id:$fid}}) "
        f"MERGE (cm)-[:{R.ASSIGNED_TO}]->(f)",
        {"cid": crew_id, "fid": flight_id},
    )
