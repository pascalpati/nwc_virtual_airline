"""
NWC Cargo Tools — MCP Server

Exposes graph query and job generation tools via the Model Context Protocol.
Designed to run standalone on any host (EC2, local) or behind a Lambda adapter.

Run locally (dev):
    python -m src.mcp.server

Run via uvicorn (production EC2):
    uvicorn src.mcp.server:app --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Optional

from dotenv import load_dotenv

load_dotenv()

import fastmcp

log = logging.getLogger(__name__)

mcp = fastmcp.FastMCP(
    name="nwc-cargo-tools",
    instructions=(
        "Tools for New Wave Cargo (NWC) airline operations: "
        "querying the knowledge graph, generating cargo jobs, and housekeeping."
    ),
)


def _gc():
    """Fresh GraphClient per request — stateless, Lambda-safe."""
    from src.knowledge_graph.graph_client import GraphClient
    return GraphClient.get()


# ── Query tools ───────────────────────────────────────────────────────────────

# Airport fields the payload-range viability check needs (cargo mix, costs,
# and take-off / landing performance inputs).
_AIRPORT_ECON_FIELDS = (
    "ap.country_code AS country_code, ap.cargo_demand_index AS cargo_demand_index, "
    "ap.typical_cargo_types AS typical_cargo_types, ap.cargo_terminal AS cargo_terminal, "
    "ap.cold_chain AS cold_chain, ap.dangerous_goods AS dangerous_goods, "
    "ap.is_hub AS is_hub, ap.fuel_price_usd_per_kg AS fuel_price_usd_per_kg, "
    "ap.landing_fee_usd_per_tonne_mtow AS landing_fee_usd_per_tonne_mtow, "
    "ap.handling_rate_usd_per_kg AS handling_rate_usd_per_kg, "
    "ap.elevation_ft AS elevation_ft, ap.longest_runway_ft AS longest_runway_ft, "
    "ap.monthly_max_temp_c AS monthly_max_temp_c, ap.terrain_limited AS terrain_limited"
)


@mcp.tool()
def query_airports(region: Optional[str] = None) -> str:
    """Return airports with current open cargo job counts and demand indices.

    Args:
        region: Filter by region ('Europe', 'Asia', 'North America', 'Oceania').
                If omitted, returns all airports.
    """
    gc = _gc()
    try:
        where  = "WHERE ap.region = $region " if region else ""
        params = {"region": region} if region else {}
        rows = gc.query(
            "MATCH (ap:Airport) "
            f"{where}"
            "OPTIONAL MATCH (ap)<-[:ORIGINATES_AT]-(cj:CargoJob {status:'AVAILABLE'}) "
            "RETURN ap.icao AS icao, ap.name AS name, ap.region AS region, "
            "ap.node_role AS node_role, ap.cargo_demand_index AS cargo_demand_index, "
            "ap.typical_cargo_types AS typical_cargo_types, "
            "ap.lat AS lat, ap.lon AS lon, count(cj) AS open_jobs, "
            "ap.country_code AS country_code, "
            "ap.fuel_price_usd_per_kg AS fuel_price_usd_per_kg, "
            "ap.landing_fee_usd_per_tonne_mtow AS landing_fee_usd_per_tonne_mtow, "
            "ap.handling_rate_usd_per_kg AS handling_rate_usd_per_kg, "
            "ap.cargo_terminal AS cargo_terminal, ap.cold_chain AS cold_chain, "
            "ap.dangerous_goods AS dangerous_goods, ap.is_hub AS is_hub, "
            "ap.elevation_ft AS elevation_ft, ap.longest_runway_ft AS longest_runway_ft, "
            "ap.monthly_max_temp_c AS monthly_max_temp_c, ap.terrain_limited AS terrain_limited "
            "ORDER BY ap.region, ap.icao",
            params,
        )
        return json.dumps([dict(r) for r in rows])
    finally:
        gc.close()


@mcp.tool()
def query_routes(region: Optional[str] = None) -> str:
    """Return the scheduled routes (CONNECTS edges, loaded from data/routes.json).

    Args:
        region: Filter by origin airport region. If omitted, returns all routes.
    """
    gc = _gc()
    try:
        where  = "WHERE o.region = $region " if region else ""
        params = {"region": region} if region else {}
        rows = gc.query(
            "MATCH (o:Airport)-[r:CONNECTS]->(d:Airport) "
            f"{where}"
            "RETURN o.icao AS frm, d.icao AS to, o.region AS region, "
            "d.region AS dest_region, r.airframes AS airframes, "
            "r.flight_numbers AS flight_numbers, r.duration_min AS duration_min "
            "ORDER BY o.region, o.icao",
            params,
        )
        return json.dumps([dict(r) for r in rows])
    finally:
        gc.close()


@mcp.tool()
def query_aircraft() -> str:
    """Return active aircraft with stationed airport, performance, weight, and fuel data."""
    gc = _gc()
    try:
        rows = gc.query(
            "MATCH (ac:Aircraft {status:'active'})-[:STATIONED_AT]->(ap:Airport) "
            "RETURN ap.icao AS station, ac.name AS name, ac.airframe_icao AS airframe, "
            "ac.home_base_icao AS home_base_icao, ac.newsky_code AS newsky_code, "
            "ac.range_nm AS range_nm, ac.fuel_capacity_kg AS fuel_capacity_kg, ac.max_cargo_weight_kg AS max_kg, "
            "ac.fuel_burn_kg_hr AS fuel_burn_kg_hr, "
            "ac.mtow_kg AS mtow_kg, ac.mlw_kg AS mlw_kg, "
            "ac.oew_kg AS oew_kg, ac.mzfw_kg AS mzfw_kg "
            "ORDER BY ap.icao"
        )
        return json.dumps([dict(r) for r in rows])
    finally:
        gc.close()


@mcp.tool()
def query_available_jobs(origin_icao: Optional[str] = None) -> str:
    """Return AVAILABLE cargo jobs with origin/destination airport details.

    Args:
        origin_icao: Filter by origin airport ICAO. If omitted, returns all available jobs.
    """
    gc = _gc()
    try:
        if origin_icao:
            cypher = (
                "MATCH (cj:CargoJob {status:'AVAILABLE'})"
                "-[:ORIGINATES_AT]->(o:Airport {icao: $icao}) "
                "MATCH (cj)-[:DESTINED_FOR]->(d:Airport) "
            )
            params: dict = {"icao": origin_icao}
        else:
            cypher = (
                "MATCH (cj:CargoJob {status:'AVAILABLE'})-[:ORIGINATES_AT]->(o:Airport) "
                "MATCH (cj)-[:DESTINED_FOR]->(d:Airport) "
            )
            params = {}
        rows = gc.query(
            cypher +
            "RETURN cj.job_id AS job_id, cj.cargo_type AS cargo_type, "
            "cj.weight_kg AS weight_kg, cj.revenue_usd AS revenue_usd, "
            "cj.priority AS priority, "
            "cj.contract_id AS contract_id, cj.description AS description, "
            "coalesce(cj.rate_jitter, 1.0) AS rate_jitter, "
            "coalesce(cj.demand_index, 50) AS demand_index, "
            "o.icao AS origin_icao, o.region AS region, "
            "o.country_code AS origin_country, "
            "o.lat AS origin_lat, o.lon AS origin_lon, "
            "d.icao AS dest_icao, d.region AS dest_region, "
            "d.country_code AS dest_country, "
            "d.lat AS dest_lat, d.lon AS dest_lon "
            "ORDER BY o.icao, d.icao",
            params,
        )
        return json.dumps([dict(r) for r in rows])
    finally:
        gc.close()


# ── Job generation tool ───────────────────────────────────────────────────────

@mcp.tool()
def generate_cargo_job(
    origin_icao: str,
    dest_icao: str,
    cargo_type: str,
    run_id: str,
) -> str:
    """Validate and create a single cargo job, writing it to the graph.

    Args:
        origin_icao: ICAO code of the origin airport (e.g. 'EGNX').
        dest_icao:   ICAO code of the destination airport (e.g. 'EDDK').
        cargo_type:  One of: perishables, fresh_salmon, pharmaceuticals, express_courier,
                     general_freight, ecommerce, automotive_parts,
                     dangerous_goods, mail_postal, outsize_heavy.
        run_id:      UUID string identifying the current agent run.
    """
    from src.agents._cargo_context import validate_job
    from src.tools.cargo_job_tool import generate_single_job, write_job_to_graph
    from src.tools.flight_calculator import haversine_nm, max_payload_kg

    gc = _gc()
    try:
        rows = gc.query(
            "MATCH (ap:Airport) WHERE ap.icao IN $icaos "
            "RETURN ap.icao AS icao, ap.name AS name, ap.region AS region, "
            "ap.node_role AS node_role, ap.cargo_demand_index AS cargo_demand_index, "
            "ap.typical_cargo_types AS typical_cargo_types, "
            "ap.annual_cargo_tonnes AS annual_cargo_tonnes, "
            "ap.lat AS lat, ap.lon AS lon, "
            "ap.elevation_ft AS elevation_ft, ap.longest_runway_ft AS longest_runway_ft, "
            "ap.monthly_max_temp_c AS monthly_max_temp_c, ap.terrain_limited AS terrain_limited",
            {"icaos": [origin_icao, dest_icao]},
        )
        ap_map = {r["icao"]: dict(r) for r in rows}

        if origin_icao not in ap_map:
            return json.dumps({"success": False, "error": f"Unknown airport: {origin_icao}"})
        if dest_icao not in ap_map:
            return json.dumps({"success": False, "error": f"Unknown airport: {dest_icao}"})

        scheduled = gc.query(
            "MATCH (:Airport {icao:$o})-[:CONNECTS]->(:Airport {icao:$d}) RETURN count(*) AS n",
            {"o": origin_icao, "d": dest_icao},
        )[0]["n"] > 0
        proposal = {"origin_icao": origin_icao, "dest_icao": dest_icao, "cargo_type": cargo_type}
        valid, reason = validate_job(
            proposal, ap_map,
            scheduled_routes={(origin_icao, dest_icao)} if scheduled else set(),
        )
        if not valid:
            return json.dumps({"success": False, "error": reason})

        # Compute route-specific payload cap from aircraft stationed at origin.
        # Takes the most restrictive limit across all aircraft that can reach dest.
        o, d = ap_map[origin_icao], ap_map[dest_icao]
        distance_nm = haversine_nm(o["lat"], o["lon"], d["lat"], d["lon"])

        ac_rows = gc.query(
            "MATCH (ac:Aircraft {status:'active'})-[:STATIONED_AT]->(ap:Airport {icao:$icao}) "
            "RETURN ac.airframe_icao AS airframe, ac.range_nm AS range_nm, ac.fuel_capacity_kg AS fuel_capacity_kg, "
            "ac.fuel_burn_kg_hr AS burn, ac.max_cargo_weight_kg AS structural_max, "
            "ac.mtow_kg AS mtow_kg, ac.mlw_kg AS mlw_kg, "
            "ac.oew_kg AS oew_kg, ac.mzfw_kg AS mzfw_kg",
            {"icao": origin_icao},
        )
        weight_cap: Optional[int] = None
        for ac in ac_rows:
            if not ac["burn"]:
                continue
            cap = max_payload_kg(
                distance_nm     = distance_nm,
                airframe_icao   = ac["airframe"] or "",
                fuel_burn_kg_hr = ac["burn"],
                mtow_kg         = ac["mtow_kg"],
                mlw_kg          = ac["mlw_kg"],
                oew_kg          = ac["oew_kg"],
                mzfw_kg         = ac["mzfw_kg"],
                fallback_max_kg = ac["structural_max"],
                range_nm        = ac["range_nm"],
                fuel_capacity_kg= ac["fuel_capacity_kg"],
                origin_airport  = o,
                dest_airport    = d,
            )
            if cap <= 0:
                continue  # beyond this aircraft's ferry range
            if weight_cap is None or cap < weight_cap:
                weight_cap = cap

        dt  = datetime.now(timezone.utc)
        job = generate_single_job(
            ap_map[origin_icao], ap_map[dest_icao], dt,
            cargo_override=cargo_type,
            max_weight_kg=weight_cap,
            run_id=run_id,
        )
        if not job:
            return json.dumps({"success": False, "error": "Job generation returned None"})

        write_job_to_graph(gc, job, origin_icao, dest_icao)
        return json.dumps({"success": True, "job_id": job["job_id"], "revenue_usd": job["revenue_usd"]})
    finally:
        gc.close()


# ── Profitability analysis tool ──────────────────────────────────────────────

@mcp.tool()
def calculate_route_profitability(
    origin_icao: str,
    dest_icao: str,
    airframe_icao: str,
    revenue_usd: float,
    detailed: bool = False,
) -> str:
    """Calculate profitability for a route using REALISTIC operating costs.

    Returns both fuel-only (fast) and realistic (accurate) profit models.

    Args:
        origin_icao:   ICAO of departure airport (e.g. 'EGNX').
        dest_icao:     ICAO of arrival airport (e.g. 'EDDK').
        airframe_icao: Aircraft type (e.g. 'B77L', 'MD11').
        revenue_usd:   Total cargo revenue in USD.
        detailed:      If True, return full cost breakdown. If False, summary only.
    """
    from src.tools.flight_calculator import (
        haversine_nm, estimate_fuel_cost, net_profit, calculate_total_profit
    )

    gc = _gc()
    try:
        # Fetch airport data
        ap_rows = gc.query(
            "MATCH (ap:Airport) WHERE ap.icao IN $icaos "
            "RETURN ap.icao AS icao, ap.lat AS lat, ap.lon AS lon, "
            "ap.country_code AS country_code, ap.is_hub AS is_hub, "
            "ap.fuel_price_usd_per_kg AS fuel_price_usd_per_kg",
            {"icaos": [origin_icao, dest_icao]},
        )
        ap_map = {r["icao"]: dict(r) for r in ap_rows}

        if origin_icao not in ap_map or dest_icao not in ap_map:
            return json.dumps({
                "success": False,
                "error": f"Unknown airport(s): {origin_icao} or {dest_icao}"
            })

        origin_ap = ap_map[origin_icao]
        dest_ap = ap_map[dest_icao]

        # Fetch aircraft data
        ac_rows = gc.query(
            "MATCH (ac:Aircraft {airframe_icao: $icao, status: 'active'}) "
            "RETURN ac.fuel_burn_kg_hr AS fuel_burn_kg_hr LIMIT 1",
            {"icao": airframe_icao},
        )
        if not ac_rows or not ac_rows[0].get("fuel_burn_kg_hr"):
            return json.dumps({
                "success": False,
                "error": f"Aircraft type {airframe_icao} not found or no fuel burn data"
            })

        fuel_burn_kg_hr = ac_rows[0]["fuel_burn_kg_hr"]
        distance_nm = haversine_nm(
            origin_ap["lat"], origin_ap["lon"],
            dest_ap["lat"], dest_ap["lon"]
        )

        departure_fuel_price = origin_ap.get("fuel_price_usd_per_kg")

        # Calculate both models
        fuel_only_profit, _ = net_profit(
            revenue_usd, distance_nm, fuel_burn_kg_hr, airframe_icao,
            departure_fuel_price
        )

        realistic_profit, costs = calculate_total_profit(
            revenue_usd, distance_nm, fuel_burn_kg_hr, airframe_icao,
            departure_fuel_price, origin_ap, dest_ap
        )

        result = {
            "success": True,
            "route": f"{origin_icao}→{dest_icao}",
            "distance_nm": round(distance_nm, 1),
            "revenue_usd": round(revenue_usd, 2),
            "fuel_only": {
                "profit_usd": round(fuel_only_profit, 2),
                "margin_pct": round(fuel_only_profit / revenue_usd * 100, 1) if revenue_usd > 0 else 0.0,
                "verdict": "PROFITABLE" if fuel_only_profit >= 0 else "LOSS",
            },
            "realistic": {
                "profit_usd": round(realistic_profit, 2),
                "margin_pct": round(realistic_profit / revenue_usd * 100, 1) if revenue_usd > 0 else 0.0,
                "verdict": "PROFITABLE" if realistic_profit >= 0 else "LOSS",
            }
        }

        if detailed and "total" in costs:
            result["realistic"]["cost_breakdown"] = {
                "fuel": round(costs.get("fuel", 0), 2),
                "crew": round(costs.get("crew", 0), 2),
                "maintenance": round(costs.get("maintenance", 0), 2),
                "landing_fee": round(costs.get("landing_fee", 0), 2),
                "handling_fee": round(costs.get("handling_fee", 0), 2),
                "insurance": round(costs.get("insurance", 0), 2),
                "atc_overflight": round(costs.get("atc_overflight", 0), 2),
                "positioning_accommodation": round(costs.get("positioning_accommodation", 0), 2),
                "total_opex": round(costs.get("total", 0), 2),
            }

        return json.dumps(result)
    finally:
        gc.close()


# ── Flight planning tool ─────────────────────────────────────────────────────

@mcp.tool()
def create_planned_flight(
    origin_icao:   str,
    dest_icao:     str,
    aircraft_name: str,
    job_ids:       list,
    run_id:        str,
) -> str:
    """Validate all constraints and create a Flight node with full relationships.

    Validates (and rejects with a clear error if any fail):
      1. Aircraft exists, is active, and is stationed at origin_icao.
      2. Aircraft does not already have a PLANNED flight this cycle.
      3. origin→dest is a scheduled route (CONNECTS edge from data/routes.json)
         and, where the schedule names specific aircraft types, the aircraft
         is one of them.
      4. Route is within the aircraft's payload-range curve: full payload up to
         range_nm, reduced payload beyond it (or at high/hot/short-runway
         airports) only while that payload pays for the flight (>= 120% of
         break-even) — or when the leg is a backhaul toward the aircraft's
         home base.
      4. All job_ids are AVAILABLE CargoJob nodes.
      5. Sum of job weights <= aircraft max_cargo_weight_kg.

    On success writes: Flight node + DEPARTS_FROM + ARRIVES_AT +
    OPERATED_BY + CARRIES (one per job) and marks jobs ASSIGNED.

    Args:
        origin_icao:   ICAO of the departure airport (e.g. 'EGNX').
        dest_icao:     ICAO of the arrival airport (e.g. 'EDDK').
        aircraft_name: Aircraft name matching Aircraft.name in the graph.
        job_ids:       List of CargoJob job_id strings to carry on this flight.
        run_id:        Planning run UUID for traceability.
    """
    from src.tools.flight_tool import create_flight
    from src.tools.flight_calculator import haversine_nm, max_payload_kg
    from src.tools.payload_range import route_capability
    from src.tools.routes import allowed_types

    gc = _gc()
    try:
        # 1. Look up aircraft — must be active and stationed at origin
        ac_rows = gc.query(
            "MATCH (ac:Aircraft {name:$name, status:'active'})-[:STATIONED_AT]->(ap:Airport) "
            "RETURN ap.icao AS station, ac.airframe_icao AS airframe, "
            "ac.newsky_code AS newsky_code, ac.home_base_icao AS home_base_icao, "
            "ac.range_nm AS range_nm, ac.fuel_capacity_kg AS fuel_capacity_kg, ac.max_cargo_weight_kg AS max_kg, "
            "ac.fuel_burn_kg_hr AS fuel_burn_kg_hr, "
            "ac.mtow_kg AS mtow_kg, ac.mlw_kg AS mlw_kg, "
            "ac.oew_kg AS oew_kg, ac.mzfw_kg AS mzfw_kg",
            {"name": aircraft_name},
        )
        if not ac_rows:
            return json.dumps({"success": False,
                               "error": f"Aircraft '{aircraft_name}' not found or not active"})
        ac = dict(ac_rows[0])
        if ac["station"] != origin_icao:
            return json.dumps({"success": False,
                               "error": f"'{aircraft_name}' is at {ac['station']}, not {origin_icao}"})

        # 2. Ensure aircraft not already assigned to a PLANNED flight
        conflict = gc.query(
            "MATCH (f:Flight {status:'PLANNED'})-[:OPERATED_BY]->(ac:Aircraft {name:$name}) "
            "RETURN count(f) AS n",
            {"name": aircraft_name},
        )
        if conflict and conflict[0]["n"] > 0:
            return json.dumps({"success": False,
                               "error": f"'{aircraft_name}' already has a PLANNED flight"})

        # 3. Look up airport coordinates
        ap_rows = gc.query(
            "MATCH (ap:Airport) WHERE ap.icao IN $icaos "
            "RETURN ap.icao AS icao, ap.lat AS lat, ap.lon AS lon, "
            f"{_AIRPORT_ECON_FIELDS}",
            {"icaos": [origin_icao, dest_icao]},
        )
        ap_map = {r["icao"]: dict(r) for r in ap_rows}
        if origin_icao not in ap_map or dest_icao not in ap_map:
            return json.dumps({"success": False,
                               "error": f"Unknown airport: {origin_icao} or {dest_icao}"})

        # 3b. Must be a scheduled route flown by an allowed aircraft type
        #     (explicit codes, or Newsky groups expanded via AIRFRAME_GROUPS).
        route = gc.query(
            "MATCH (:Airport {icao:$o})-[r:CONNECTS]->(:Airport {icao:$d}) "
            "RETURN r.airframes AS airframes",
            {"o": origin_icao, "d": dest_icao},
        )
        if not route:
            return json.dumps({"success": False,
                               "error": f"{origin_icao}→{dest_icao} is not a scheduled route"})
        allowed = route[0]["airframes"] or []
        if allowed and ac.get("newsky_code") not in allowed_types(allowed):
            return json.dumps({"success": False,
                               "error": (f"{origin_icao}→{dest_icao} is scheduled for "
                                         f"{', '.join(allowed)} only; '{aircraft_name}' is "
                                         f"{ac.get('newsky_code')}")})

        # 4. Payload-range check.  range_nm is the range at MAX payload; beyond it
        #    the aircraft may still fly with a reduced load if that load pays
        #    for the flight (src/tools/payload_range.py).
        o, d = ap_map[origin_icao], ap_map[dest_icao]
        distance_nm = haversine_nm(o["lat"], o["lon"], d["lat"], d["lon"])
        capability = route_capability({**ac, "airframe_icao": ac["airframe"]}, distance_nm, o, d)
        if capability["status"] == "out_of_range":
            return json.dumps({"success": False,
                               "error": (f"Route {distance_nm:.0f}nm is beyond "
                                         f"'{aircraft_name}' ferry range")})
        # A leg that does not pay is still allowed as a BACKHAUL: the aircraft
        # is away from its home base and this leg takes it closer to home.
        toward_home = False
        home_icao = ac.get("home_base_icao")
        if capability["status"] == "uneconomic" and home_icao and home_icao != origin_icao:
            home_row = gc.query("MATCH (ap:Airport {icao:$i}) RETURN ap.lat AS lat, ap.lon AS lon",
                                {"i": home_icao})
            if home_row:
                h = home_row[0]
                toward_home = dest_icao == home_icao or (
                    haversine_nm(d["lat"], d["lon"], h["lat"], h["lon"])
                    < haversine_nm(o["lat"], o["lon"], h["lat"], h["lon"]))
        if capability["status"] == "uneconomic" and not toward_home:
            return json.dumps({"success": False,
                               "error": (f"Route {distance_nm:.0f}nm is beyond '{aircraft_name}' "
                                         f"max-payload range ({ac['range_nm']}nm); the "
                                         f"{capability['max_payload_kg']}kg it can still carry is "
                                         f"below 120% of break-even "
                                         f"({capability.get('breakeven_kg')}kg)")})

        # 5. Validate jobs are AVAILABLE and within weight capacity
        job_rows = gc.query(
            "MATCH (cj:CargoJob) WHERE cj.job_id IN $ids "
            "RETURN cj.job_id AS job_id, cj.weight_kg AS weight_kg, cj.status AS status",
            {"ids": job_ids},
        )
        found = {r["job_id"] for r in job_rows}
        missing = [jid for jid in job_ids if jid not in found]
        if missing:
            return json.dumps({"success": False, "error": f"Job IDs not found: {missing}"})

        unavailable = [r["job_id"] for r in job_rows if r["status"] != "AVAILABLE"]
        if unavailable:
            return json.dumps({"success": False, "error": f"Jobs not AVAILABLE: {unavailable}"})

        total_weight = sum(r["weight_kg"] or 0 for r in job_rows)

        # Route-specific payload limit (distance + fuel + weight formula)
        route_max_kg = max_payload_kg(
            distance_nm     = distance_nm,
            airframe_icao   = ac["airframe"],
            fuel_burn_kg_hr = ac["fuel_burn_kg_hr"] or 0,
            mtow_kg         = ac["mtow_kg"],
            mlw_kg          = ac["mlw_kg"],
            oew_kg          = ac["oew_kg"],
            mzfw_kg         = ac["mzfw_kg"],
            fallback_max_kg = ac["max_kg"],
            range_nm        = ac["range_nm"],
            fuel_capacity_kg= ac["fuel_capacity_kg"],
            origin_airport  = o,
            dest_airport    = d,
        )
        if total_weight > route_max_kg:
            return json.dumps({"success": False,
                               "error": (f"Payload {total_weight:.0f}kg exceeds "
                                         f"'{aircraft_name}' route limit {route_max_kg}kg "
                                         f"({distance_nm:.0f}nm, structural max {ac['max_kg']}kg)")})

        # 6. All checks pass — create the flight
        result = create_flight(
            gc=gc,
            origin_icao=origin_icao, dest_icao=dest_icao,
            aircraft_name=aircraft_name, airframe_icao=ac["airframe"],
            job_ids=job_ids, payload_kg=total_weight,
            origin_lat=o["lat"], origin_lon=o["lon"],
            dest_lat=d["lat"], dest_lon=d["lon"],
            scheduled_dep=datetime.now(timezone.utc),
        )
        return json.dumps({"success": True, **result})
    finally:
        gc.close()


# ── Housekeeping tools ────────────────────────────────────────────────────────

@mcp.tool()
def expire_stale_jobs() -> str:
    """Mark AVAILABLE jobs past their expiry time as EXPIRED. Returns count."""
    from src.tools.cargo_job_tool import expire_stale_jobs as _expire
    gc = _gc()
    try:
        return json.dumps({"expired": _expire(gc)})
    finally:
        gc.close()


@mcp.tool()
def purge_old_jobs(retain_days: int = 3) -> str:
    """Permanently delete EXPIRED jobs older than retain_days. Returns count."""
    from src.tools.cargo_job_tool import purge_old_jobs as _purge
    gc = _gc()
    try:
        return json.dumps({"purged": _purge(gc, retain_days)})
    finally:
        gc.close()


# ── ASGI app (uvicorn / EC2 entry-point) ─────────────────────────────────────

app = mcp.http_app(path="/mcp")

if __name__ == "__main__":
    import uvicorn
    logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
    log.info("Starting NWC MCP server on http://0.0.0.0:8000/mcp")
    uvicorn.run(app, host="0.0.0.0", port=8000)
