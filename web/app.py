#!/usr/bin/env python3
"""
NWC Route Profitability Web Interface
Flask API server for route visualization with operating costs
Run: python -m web.app
Or: gunicorn -w 4 -b 0.0.0.0:80 web.app:app
"""

import sys
import math
import logging
from pathlib import Path
from flask import Flask, jsonify, render_template, send_from_directory
from flask_cors import CORS
from dotenv import load_dotenv

# Setup paths and logging
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

# Flask app
app = Flask(__name__, template_folder="templates", static_folder="static")
CORS(app)

# ── Import after path setup ────────────────────────────────────────────────────
from src.knowledge_graph.graph_client import GraphClient
from src.tools.operating_costs import calculate_total_opex
from src.tools.flight_calculator import calculate_revenue
from src.integrations.simbrief_client import build_dispatch_url

# ── Helpers: Distance & tier ───────────────────────────────────────────────────
def haversine_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in nautical miles."""
    R_NM = 3440.065
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return round(2 * R_NM * math.asin(math.sqrt(a)), 1)


def infer_tier(distance_nm: float) -> str:
    """Classify a route by distance when no CONNECTS edge tier is available."""
    if distance_nm < 250:
        return 'stol'
    elif distance_nm < 600:
        return 'feeder'
    elif distance_nm < 3_000:
        return 'regional'
    else:
        return 'intercontinental'


def discover_routes(gc) -> list[dict]:
    """Discover operational routes dynamically from cargo flows.

    A route exists when:
      - An active aircraft is stationed at the origin airport, AND
      - At least one active CargoJob originates there and is destined for that airport.

    NZ postal routes (pre-defined CONNECTS edges) are merged in so the
    contractual postal network always appears even between cargo cycles.

    Returns a list of dicts: {frm, to, distance_nm, tier, o_lat, o_lon, d_lat, d_lon}
    """
    # 1. Dynamic routes — cargo-flow derived (all regions)
    dynamic = gc.query(
        "MATCH (ac:Aircraft {status: 'active'})-[:STATIONED_AT]->(o:Airport) "
        "MATCH (j:CargoJob)-[:ORIGINATES_AT]->(o) "
        "WHERE j.status IN ['AVAILABLE', 'ASSIGNED'] "
        "MATCH (j)-[:DESTINED_FOR]->(d:Airport) "
        "WHERE d.icao <> o.icao "
        "RETURN DISTINCT o.icao AS frm, o.lat AS o_lat, o.lon AS o_lon, "
        "d.icao AS to, d.lat AS d_lat, d.lon AS d_lon"
    )

    # 2. NZ static postal/trunk CONNECTS edges (always include)
    nz_static = gc.query(
        "MATCH (o:Airport)-[c:CONNECTS]->(d:Airport) "
        "WHERE o.icao STARTS WITH 'NZ' OR d.icao STARTS WITH 'NZ' "
        "RETURN o.icao AS frm, o.lat AS o_lat, o.lon AS o_lon, "
        "d.icao AS to, d.lat AS d_lat, d.lon AS d_lon, "
        "c.distance_nm AS distance_nm, c.tier AS tier"
    )

    # Merge — keyed by (frm, to) so no duplicates
    seen: dict[tuple, dict] = {}

    for r in nz_static:
        key = (r['frm'], r['to'])
        seen[key] = {
            'frm': r['frm'], 'to': r['to'],
            'o_lat': r['o_lat'], 'o_lon': r['o_lon'],
            'd_lat': r['d_lat'], 'd_lon': r['d_lon'],
            'distance_nm': r['distance_nm'],
            'tier': r['tier'],
        }

    for r in dynamic:
        key = (r['frm'], r['to'])
        if key not in seen:
            dist = haversine_nm(r['o_lat'], r['o_lon'], r['d_lat'], r['d_lon'])
            seen[key] = {
                'frm': r['frm'], 'to': r['to'],
                'o_lat': r['o_lat'], 'o_lon': r['o_lon'],
                'd_lat': r['d_lat'], 'd_lon': r['d_lon'],
                'distance_nm': dist,
                'tier': infer_tier(dist),
            }

    return list(seen.values())


# ── Helper: Color by viability ─────────────────────────────────────────────────
def route_color(margin_pct):
    """Return color based on profit margin."""
    if margin_pct >= 50:
        return "#00CC00"      # Green: excellent (>50%)
    elif margin_pct >= 0:
        return "#FFCC00"      # Yellow: viable (0-50%)
    else:
        return "#FF3333"      # Red: unviable (<0%)

# ── Helper: Enrich route with costs ────────────────────────────────────────────
def enrich_route(route, airport_map=None, gc=None):
    """Calculate costs and profitability for a route using REAL cargo data
    and the ACTUAL aircraft stationed at the origin airport.

    Args:
        route: Route dict with frm, to, distance_nm, tier
        airport_map: Pre-fetched airport dict {icao: {country_code, is_hub, fuel_price_usd_per_kg, ...}}
        gc: GraphClient instance for querying cargo jobs and aircraft
    """
    try:
        distance_nm = route.get('distance_nm', 1000)
        frm = route.get('frm')
        to = route.get('to')

        if airport_map is None:
            airport_map = {}
        origin_ap = airport_map.get(frm, {'country_code': 'US', 'is_hub': False, 'fuel_price_usd_per_kg': 0.70})
        dest_ap   = airport_map.get(to,  {'country_code': 'US', 'is_hub': False, 'fuel_price_usd_per_kg': 0.70})

        if not gc:
            return {**route, 'revenue': None, 'profit': None, 'opex': None,
                    'margin_pct': None, 'viable': False, 'color': '#808080',
                    'note': 'No graph client'}

        # ── 1. Aircraft stationed at origin ───────────────────────────────────
        # Use the actual aircraft stationed at the origin — airframe, burn rate, payload cap.
        ac_rows = gc.query(
            "MATCH (ac:Aircraft)-[:STATIONED_AT]->(ap:Airport {icao: $icao}) "
            "WHERE ac.status = 'active' "
            "RETURN ac.name AS aircraft_name, ac.airframe_icao AS airframe, "
            "ac.fuel_burn_kg_hr AS burn_kg_hr, ac.max_cargo_weight_kg AS max_payload_kg "
            "ORDER BY ac.max_cargo_weight_kg DESC LIMIT 1",
            {"icao": frm}
        )
        if not ac_rows:
            # No aircraft stationed here — cannot calculate realistic costs
            return {**route, 'revenue': None, 'profit': None, 'opex': None,
                    'margin_pct': None, 'viable': False, 'color': '#808080',
                    'note': f'No aircraft stationed at {frm}'}

        aircraft_name   = ac_rows[0]['aircraft_name']
        airframe        = ac_rows[0]['airframe']       or 'B77L'
        fuel_burn_kg_hr = ac_rows[0]['burn_kg_hr']    or 6850
        max_payload_kg  = ac_rows[0]['max_payload_kg'] or 50000

        # ── 2. Cargo jobs for this route — revenue calculated on read ─────────
        # Fetch raw job inputs and recompute revenue using current yield rates.
        # rate_jitter is frozen at job creation so per-job market variation is
        # preserved, but the base yield always reflects the latest rate card.
        job_rows = gc.query(
            "MATCH (o:Airport {icao: $frm})<-[:ORIGINATES_AT]-(j:CargoJob)"
            "-[:DESTINED_FOR]->(d:Airport {icao: $to}) "
            "WHERE j.status = 'AVAILABLE' "
            "RETURN j.cargo_type AS cargo_type, j.weight_kg AS weight_kg, "
            "coalesce(j.rate_jitter, 1.0) AS rate_jitter, "
            "coalesce(j.demand_index, 50) AS demand_index",
            {"frm": frm, "to": to}
        )

        if not job_rows:
            return {**route, 'revenue': None, 'profit': None, 'opex': None,
                    'margin_pct': None, 'viable': False, 'color': '#808080',
                    'note': 'No active cargo jobs on this route'}

        origin_cc = origin_ap.get('country_code')
        dest_cc   = dest_ap.get('country_code')
        total_revenue   = sum(
            calculate_revenue(
                weight_kg=j['weight_kg'],
                distance_nm=distance_nm,
                cargo_type=j['cargo_type'],
                demand_index=int(j['demand_index'] or 50),
                rate_jitter=float(j['rate_jitter'] or 1.0),
                origin_country=origin_cc,
                dest_country=dest_cc,
            )
            for j in job_rows
        )
        total_weight_kg = sum(j['weight_kg'] for j in job_rows)
        cargo_count     = len(job_rows)

        if total_revenue <= 0:
            return {**route, 'revenue': None, 'profit': None, 'opex': None,
                    'margin_pct': None, 'viable': False, 'color': '#808080',
                    'note': 'Zero revenue cargo jobs'}

        # Clamp weight to aircraft payload capacity; revenue scales proportionally.
        # Utilisation always reflects how full the aircraft is (payload / capacity).
        if max_payload_kg > 0:
            if total_weight_kg > max_payload_kg:
                # Overloaded: scale revenue to the fraction that can be loaded, then cap weight
                scale_factor     = max_payload_kg / total_weight_kg
                total_revenue    = total_revenue * scale_factor
                total_weight_kg  = max_payload_kg
            # Utilisation = actual payload loaded / aircraft capacity (always 100% when overloaded)
            payload_utilisation = total_weight_kg / max_payload_kg
        else:
            payload_utilisation = 0.0

        # ── 3. Fuel price from origin airport ─────────────────────────────────
        fuel_price_per_kg = origin_ap.get('fuel_price_usd_per_kg') or 0.70

        # ── 4. Full operating cost calculation ───────────────────────────────
        from src.tools.flight_calculator import calculate_total_profit
        profit_usd, costs = calculate_total_profit(
            revenue_usd=total_revenue,
            distance_nm=distance_nm,
            fuel_burn_kg_hr=fuel_burn_kg_hr,
            airframe_icao=airframe,
            departure_fuel_price_usd_per_kg=fuel_price_per_kg,
            origin_airport=origin_ap,
            dest_airport=dest_ap,
            payload_kg=total_weight_kg,
        )

        margin_pct = (profit_usd / total_revenue * 100) if total_revenue > 0 else 0

        return {
            **route,
            'revenue': round(total_revenue, 2),
            'opex': {k: round(v, 2) if isinstance(v, float) else v for k, v in costs.items()},
            'profit': round(profit_usd, 2),
            'margin_pct': round(margin_pct, 2),
            'viable': profit_usd >= 0,
            'color': route_color(margin_pct),
            'aircraft': airframe,
            'aircraft_name': aircraft_name,
            'cargo_jobs': cargo_count,
            'payload_kg': round(total_weight_kg, 0),
            'payload_utilisation_pct': round(payload_utilisation * 100, 1),
        }
    except Exception as e:
        logger.error(f"Error enriching route {route.get('frm', '?')}→{route.get('to', '?')}: {e}")
        return {
            **route,
            'revenue': None,
            'profit': None,
            'opex': None,
            'margin_pct': None,
            'viable': False,
            'color': '#808080',
            'error': str(e)
        }

# ── API: /api/routes ───────────────────────────────────────────────────────────
@app.route('/api/routes')
def get_routes():
    """Return all operational routes discovered from cargo flows + NZ postal CONNECTS."""
    gc = GraphClient.get()
    try:
        airports = gc.query(
            "MATCH (ap:Airport) "
            "RETURN ap.icao AS icao, ap.country_code AS country_code, ap.is_hub AS is_hub, "
            "ap.fuel_price_usd_per_kg AS fuel_price_usd_per_kg, "
            "ap.landing_fee_usd_per_tonne_mtow AS landing_fee_usd_per_tonne_mtow, "
            "ap.handling_rate_usd_per_kg AS handling_rate_usd_per_kg"
        )
        ap_index = {a['icao']: a for a in airports}

        routes = discover_routes(gc)

        enriched = [enrich_route(r, ap_index, gc) for r in routes]
        enriched = [e for e in enriched if e.get('revenue') is not None]
        return jsonify(enriched)
    finally:
        gc.close()

# ── API: /api/map ─────────────────────────────────────────────────────────────
@app.route('/api/map')
def get_map():
    """Return GeoJSON FeatureCollection — routes discovered from cargo flows + NZ postal."""
    gc = GraphClient.get()
    try:
        airports = gc.query(
            "MATCH (ap:Airport) "
            "RETURN ap.icao AS icao, ap.lat AS lat, ap.lon AS lon, "
            "ap.country_code AS country_code, ap.is_hub AS is_hub, "
            "ap.fuel_price_usd_per_kg AS fuel_price_usd_per_kg, "
            "ap.landing_fee_usd_per_tonne_mtow AS landing_fee_usd_per_tonne_mtow, "
            "ap.handling_rate_usd_per_kg AS handling_rate_usd_per_kg"
        )
        ap_index = {a['icao']: a for a in airports}

        routes = discover_routes(gc)

        features = []
        for route in routes:
            enriched = enrich_route(route, ap_index, gc)

            if enriched.get('revenue') is None:
                continue

            frm, to = route['frm'], route['to']
            if frm not in ap_index or to not in ap_index:
                continue

            # Coordinates come from the discover_routes dict (already fetched)
            o_coords = [route['o_lon'], route['o_lat']]
            d_coords = [route['d_lon'], route['d_lat']]

            feature = {
                'type': 'Feature',
                'geometry': {
                    'type': 'LineString',
                    'coordinates': [o_coords, d_coords]
                },
                'properties': {
                    'from': enriched['frm'],
                    'to': enriched['to'],
                    'distance_nm': enriched['distance_nm'],
                    'tier': enriched.get('tier'),
                    'aircraft': enriched.get('aircraft'),
                    'aircraft_name': enriched.get('aircraft_name'),
                    # Cargo
                    'cargo_jobs': enriched.get('cargo_jobs'),
                    'payload_kg': enriched.get('payload_kg'),
                    'payload_utilisation_pct': enriched.get('payload_utilisation_pct'),
                    # Financials
                    'revenue': enriched.get('revenue'),
                    'profit': enriched.get('profit'),
                    'margin_pct': enriched.get('margin_pct'),
                    'viable': enriched.get('viable'),
                    'color': enriched.get('color'),
                    # Opex breakdown (flat, so JS can access directly)
                    'opex_fuel': (enriched.get('opex') or {}).get('fuel'),
                    'opex_crew': (enriched.get('opex') or {}).get('crew'),
                    'opex_maintenance': (enriched.get('opex') or {}).get('maintenance'),
                    'opex_landing': (enriched.get('opex') or {}).get('landing_fee'),
                    'opex_handling': (enriched.get('opex') or {}).get('handling_fee'),
                    'opex_insurance': (enriched.get('opex') or {}).get('insurance'),
                    'opex_atc': (enriched.get('opex') or {}).get('atc_overflight'),
                    'opex_positioning': (enriched.get('opex') or {}).get('positioning_accommodation'),
                    'opex_total': (enriched.get('opex') or {}).get('total'),
                }
            }
            features.append(feature)
        
        return jsonify({
            'type': 'FeatureCollection',
            'features': features
        })
    finally:
        gc.close()

# ── API: /api/airports ─────────────────────────────────────────────────────────
@app.route('/api/airports')
def get_airports():
    """Return airports with profitability summary."""
    gc = GraphClient.get()
    try:
        airports = gc.query(
            "MATCH (ap:Airport) "
            "OPTIONAL MATCH (ac:Aircraft)-[:STATIONED_AT]->(ap) WHERE ac.status = 'active' "
            "RETURN ap.icao AS icao, ap.name AS name, ap.lat AS lat, ap.lon AS lon, "
            "count(ac) > 0 AS has_aircraft, "
            "collect(distinct ac.airframe_icao) AS aircraft_types"
        )
        return jsonify([dict(a) for a in airports])
    finally:
        gc.close()

# ── API: /health ───────────────────────────────────────────────────────────────
@app.route('/api/health')
def health():
    """Health check endpoint."""
    gc = GraphClient.get()
    try:
        count = gc.query("MATCH (r:Airport) RETURN count(r) AS count")
        num_airports = count[0]['count'] if count else 0
        
        # Dynamic route count: distinct O-D pairs with stationed aircraft + active cargo
        route_rows = gc.query(
            "MATCH (ac:Aircraft {status: 'active'})-[:STATIONED_AT]->(o:Airport) "
            "MATCH (j:CargoJob)-[:ORIGINATES_AT]->(o) "
            "WHERE j.status IN ['AVAILABLE', 'ASSIGNED'] "
            "MATCH (j)-[:DESTINED_FOR]->(d:Airport) WHERE d.icao <> o.icao "
            "RETURN count(DISTINCT [o.icao, d.icao]) AS cnt"
        )
        num_routes = route_rows[0]['cnt'] if route_rows else 0

        nz_rows = gc.query("MATCH ()-[c:CONNECTS]->() RETURN count(c) AS cnt")
        num_nz_connects = nz_rows[0]['cnt'] if nz_rows else 0

        return jsonify({
            'status': 'ok',
            'airports': num_airports,
            'dynamic_routes': num_routes,
            'nz_postal_connects': num_nz_connects,
        })
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return jsonify({'status': 'error', 'error': str(e)}), 500
    finally:
        gc.close()

# ── API: /api/simbrief/dispatch ───────────────────────────────────────────────
@app.route('/api/simbrief/dispatch')
def simbrief_dispatch():
    """
    Generate a SimBrief flight plan via the v2 /plan/generate API and return
    a direct briefing URL for the already-generated plan.

    Query params:
      orig          ICAO of origin airport
      dest          ICAO of destination airport
      aircraft_name Full aircraft name as stored in Neo4j (e.g. "MD-11 US 1")
      cargo_kg      Cargo weight in kg (default: 25000)

    Returns JSON: { url, fltnum, callsign, static_id, simbrief_profile_id }

    Requires the Navigraph token to have the 'ofp' scope.
    Speed flags maps=-1 / notams=0 / firnot=0 are applied automatically.
    """
    from flask import request as freq
    from src.integrations.navigraph_auth import NavigraphAuth
    from src.integrations.simbrief_client import generate_plan

    orig          = freq.args.get('orig', '').upper()
    dest          = freq.args.get('dest', '').upper()
    aircraft_name = freq.args.get('aircraft_name', '')
    cargo_kg      = int(freq.args.get('cargo_kg', 25000))

    if not orig or not dest or not aircraft_name:
        return jsonify({'error': 'orig, dest and aircraft_name are required'}), 400

    gc = GraphClient.get()
    try:
        auth = NavigraphAuth.from_secrets()
        url, ids = generate_plan(orig, dest, aircraft_name, cargo_kg, gc, auth)
        return jsonify({'url': url, **ids})
    except ValueError as e:
        return jsonify({'error': str(e)}), 422
    except Exception as e:
        logger.error(f'SimBrief dispatch error: {e}')
        return jsonify({'error': str(e)}), 500
    finally:
        gc.close()


# ── API: /api/simbrief/record ─────────────────────────────────────────────────
@app.route('/api/simbrief/record')
def simbrief_record():
    """
    Fetch the OFP from SimBrief and record the flight in Neo4j.

    Query params:
      orig          ICAO of origin airport
      dest          ICAO of destination airport
      aircraft_name Full aircraft name as stored in Neo4j
      static_id     The static_id that was passed to SimBrief dispatch

    Validation layers:
      1. Re-derive expected static_id from Neo4j — must match the provided one.
      2. Fetch OFP from SimBrief — 404 means plan not generated yet.
      3. Confirm OFP origin/dest match orig/dest — catches wrong-route plans.

    On success: creates a LANDED Flight node, marks cargo jobs DELIVERED,
    moves the aircraft to the destination airport.
    """
    from flask import request as freq
    from src.integrations.navigraph_auth import NavigraphAuth
    from src.integrations.simbrief_client import fetch_ofp
    import uuid
    from datetime import datetime, timezone

    orig          = freq.args.get('orig', '').upper()
    dest          = freq.args.get('dest', '').upper()
    aircraft_name = freq.args.get('aircraft_name', '')
    static_id     = freq.args.get('static_id', '')

    if not all([orig, dest, aircraft_name, static_id]):
        return jsonify({'error': 'orig, dest, aircraft_name and static_id are required'}), 400

    gc = GraphClient.get()
    try:
        # ── 1. Validate static_id against Neo4j ──────────────────────────────
        _, ids = build_dispatch_url(orig, dest, aircraft_name, 0, gc)
        expected = ids['static_id']
        if static_id != expected:
            return jsonify({
                'error': f'Route mismatch: static_id {static_id!r} does not match '
                         f'expected {expected!r} for {orig}→{dest} / {aircraft_name}.'
            }), 422

        # ── 2. Fetch OFP from SimBrief ────────────────────────────────────────
        try:
            auth = NavigraphAuth.from_secrets()
            ofp  = fetch_ofp(static_id, auth)
        except RuntimeError as e:
            if '404' in str(e):
                return jsonify({
                    'error': 'No flight plan found in SimBrief for this route. '
                             'Click "Plan in SimBrief" and generate the plan first.'
                }), 404
            raise

        # ── 3. Validate OFP origin/dest ───────────────────────────────────────
        ofp_orig = (ofp.get('origin', {}).get('icao_code') or '').upper()
        ofp_dest = (ofp.get('destination', {}).get('icao_code') or '').upper()
        if ofp_orig != orig or ofp_dest != dest:
            return jsonify({
                'error': f'SimBrief plan is for {ofp_orig}→{ofp_dest}, '
                         f'but this route is {orig}→{dest}. Regenerate the plan.'
            }), 409

        # ── 4. Pull OFP data ──────────────────────────────────────────────────
        general    = ofp.get('general', {})
        fuel       = ofp.get('fuel', {})
        now_iso    = datetime.now(timezone.utc).isoformat()
        flight_id  = str(uuid.uuid4())
        flt_number = ids['fltnum']

        # Fuel breakdown (all kg)
        block_fuel   = float(fuel.get('plan_ramp')    or 0)  # ramp = trip+cont+alt+res+taxi
        trip_fuel    = float(fuel.get('enroute')      or 0)
        cont_fuel    = float(fuel.get('contingency')  or 0)
        alt_fuel     = float(fuel.get('alternate')    or 0)
        res_fuel     = float(fuel.get('reserve')      or 0)
        taxi_fuel    = float(fuel.get('taxi')         or 0)

        # Weight & performance
        payload_kg   = float(general.get('payload')           or 0)  # actual cargo+bags — NOT zfw
        zfw_kg       = float(general.get('zfw')               or 0)
        tow_kg       = float(general.get('tow')               or 0)
        ldw_kg       = float(general.get('ldw')               or 0)
        distance     = float(general.get('dist')              or 0)
        cruise_alt   = str(general.get('initial_altitude')    or '')
        cruise_mach  = float(general.get('cruise_mach')       or 0)
        route_string = str(general.get('route')               or '')

        # ── 5. Write Flight node ──────────────────────────────────────────────
        from src.knowledge_graph.schema import Labels, OFPNode
        gc.upsert_node(Labels.FLIGHT, {'flight_id': flight_id}, {
            'flight_id':        flight_id,
            'flight_number':    f"NWC{flt_number}",
            'status':           'LANDED',
            'origin_icao':      orig,
            'destination_icao': dest,
            'aircraft_name':    aircraft_name,
            'scheduled_dep':    now_iso,
            'scheduled_arr':    now_iso,
            'actual_dep':       now_iso,
            'actual_arr':       now_iso,
            'block_fuel_kg':    block_fuel,
            'payload_kg':       payload_kg,
            'distance_nm':      distance,
            'ofp_id':           static_id,
        })

        # ── 5b. Write OFP node and link to Flight via HAS_OFP ─────────────────
        ofp_node = OFPNode(
            ofp_id              = static_id,
            block_fuel_kg       = block_fuel,
            trip_fuel_kg        = trip_fuel,
            contingency_fuel_kg = cont_fuel,
            alternate_fuel_kg   = alt_fuel,
            reserve_fuel_kg     = res_fuel,
            taxi_fuel_kg        = taxi_fuel,
            payload_kg          = payload_kg,
            zfw_kg              = zfw_kg,
            tow_kg              = tow_kg,
            ldw_kg              = ldw_kg,
            cruise_altitude     = cruise_alt,
            cruise_mach         = cruise_mach,
            route_string        = route_string,
            generated_at        = now_iso,
        )
        gc.upsert_node(Labels.OFP, {'ofp_id': static_id}, ofp_node.to_props())
        gc.write(
            "MATCH (f:Flight {flight_id:$fid}), (o:OFP {ofp_id:$oid}) "
            "MERGE (f)-[:HAS_OFP]->(o)",
            {'fid': flight_id, 'oid': static_id}
        )

        # Link flight to airports and aircraft
        gc.write(
            "MATCH (f:Flight {flight_id:$fid}), (a:Airport {icao:$icao}) "
            "MERGE (f)-[:DEPARTS_FROM]->(a)",
            {'fid': flight_id, 'icao': orig}
        )
        gc.write(
            "MATCH (f:Flight {flight_id:$fid}), (a:Airport {icao:$icao}) "
            "MERGE (f)-[:ARRIVES_AT]->(a)",
            {'fid': flight_id, 'icao': dest}
        )
        gc.write(
            "MATCH (f:Flight {flight_id:$fid}), (ac:Aircraft {name:$name}) "
            "MERGE (f)-[:OPERATED_BY]->(ac)",
            {'fid': flight_id, 'name': aircraft_name}
        )

        # ── 6. Carry + deliver cargo jobs for this route (capped to aircraft payload) ──
        # Fetch aircraft max cargo capacity
        ac_cap = gc.query(
            "MATCH (ac:Aircraft {name:$name}) RETURN ac.max_cargo_weight_kg AS max_kg",
            {'name': aircraft_name}
        )
        max_cargo_kg = (ac_cap[0]['max_kg'] or 999999) if ac_cap else 999999

        # Fetch jobs FIFO (oldest first) with their weights
        job_rows = gc.query(
            "MATCH (o:Airport {icao:$orig})<-[:ORIGINATES_AT]-(j:CargoJob)"
            "-[:DESTINED_FOR]->(d:Airport {icao:$dest}) "
            "WHERE j.status IN ['AVAILABLE','ASSIGNED'] "
            "RETURN j.job_id AS job_id, j.weight_kg AS weight_kg "
            "ORDER BY j.created_at ASC",
            {'orig': orig, 'dest': dest}
        )

        # Greedily fill to max payload — skip jobs that don't fit, keep trying smaller ones
        job_ids   = []
        carried_kg = 0.0
        for row in job_rows:
            w = row['weight_kg'] or 0
            if carried_kg + w <= max_cargo_kg:
                job_ids.append(row['job_id'])
                carried_kg += w

        if job_ids:
            gc.write(
                "MATCH (f:Flight {flight_id:$fid}), (cj:CargoJob) "
                "WHERE cj.job_id IN $ids "
                "MERGE (f)-[:CARRIES]->(cj) "
                "SET cj.status='DELIVERED', cj.assigned_flight_id=$fid",
                {'fid': flight_id, 'ids': job_ids}
            )

        # ── 7. Move aircraft to destination ───────────────────────────────────
        gc.write(
            "MATCH (ac:Aircraft {name:$name})-[old:STATIONED_AT]->() DELETE old",
            {'name': aircraft_name}
        )
        gc.write(
            "MATCH (ac:Aircraft {name:$name}), (ap:Airport {icao:$icao}) "
            "MERGE (ac)-[:STATIONED_AT]->(ap)",
            {'name': aircraft_name, 'icao': dest}
        )

        logger.info('Flight recorded: %s NWC%s %s→%s  jobs=%d  fuel=%.0fkg',
                    aircraft_name, flt_number, orig, dest, len(job_ids), block_fuel)

        return jsonify({
            'flight_id':     flight_id,
            'flight_number': f"NWC{flt_number}",
            'origin':        orig,
            'destination':   dest,
            'aircraft':      aircraft_name,
            'jobs_delivered': len(job_ids),
            'block_fuel_kg': block_fuel,
        })

    except ValueError as e:
        return jsonify({'error': str(e)}), 422
    except Exception as e:
        logger.error(f'SimBrief record error: {e}')
        return jsonify({'error': str(e)}), 500
    finally:
        gc.close()


# ── Pages ──────────────────────────────────────────────────────────────────────
@app.route('/')
def index():
    """Serve main map page."""
    return render_template('index.html')

@app.route('/routes')
def routes_page():
    """Serve routes table page."""
    return render_template('routes.html')

# ── Static files ───────────────────────────────────────────────────────────────
@app.route('/static/<path:path>')
def send_static(path):
    """Serve static files."""
    return send_from_directory('static', path)

# ── Error handlers ─────────────────────────────────────────────────────────────
@app.errorhandler(404)
def not_found(e):
    return jsonify({'error': 'Not found'}), 404

@app.errorhandler(500)
def server_error(e):
    logger.error(f"Server error: {e}")
    return jsonify({'error': 'Server error'}), 500

# ── Main ───────────────────────────────────────────────────────────────────────
if __name__ == '__main__':
    logger.info("Starting NWC Route Profitability Web Server")
    logger.info("http://0.0.0.0:5000")
    app.run(host='0.0.0.0', port=5000, debug=False)
