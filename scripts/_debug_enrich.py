"""Debug why enrich_route returns None for most routes."""
import sys, traceback
sys.path.insert(0, '.')
from dotenv import load_dotenv; load_dotenv()
from src.knowledge_graph.graph_client import GraphClient
from src.tools.flight_calculator import haversine_nm, calculate_total_profit, calculate_revenue

gc = GraphClient.get()

# Same airport query as web/app.py get_routes
airports = gc.query(
    "MATCH (ap:Airport) "
    "RETURN ap.icao AS icao, ap.country_code AS country_code, ap.is_hub AS is_hub, "
    "ap.fuel_price_usd_per_kg AS fuel_price_usd_per_kg, "
    "ap.landing_fee_usd_per_tonne_mtow AS landing_fee_usd_per_tonne_mtow, "
    "ap.handling_rate_usd_per_kg AS handling_rate_usd_per_kg"
)
ap_map = {a['icao']: a for a in airports}
print(f"Airports in map: {len(ap_map)}")

# Test a few failing routes manually
test_pairs = [('EGNX', 'EDDH'), ('RJTT', 'VHHH'), ('VHHH', 'ZSPD'), ('CYYZ', 'KJFK'), ('ZSPD', 'VTBS')]

for frm, to in test_pairs:
    print(f"\n--- {frm} -> {to} ---")
    origin_ap = ap_map.get(frm, {})
    dest_ap   = ap_map.get(to, {})
    print(f"  origin_ap keys: {list(origin_ap.keys()) if origin_ap else 'NOT IN MAP'}")
    print(f"  dest_ap keys:   {list(dest_ap.keys()) if dest_ap else 'NOT IN MAP'}")

    # Aircraft
    ac_rows = gc.query(
        "MATCH (ac:Aircraft {status:'active'})-[:STATIONED_AT]->(ap:Airport {icao:$icao}) "
        "RETURN ac.airframe_icao AS airframe, ac.fuel_burn_kg_hr AS burn, ac.max_cargo_weight_kg AS cap LIMIT 1",
        {"icao": frm}
    )
    if not ac_rows:
        print(f"  NO AIRCRAFT at {frm}")
        continue
    airframe = ac_rows[0]['airframe']
    burn = ac_rows[0]['burn']
    cap  = ac_rows[0]['cap']
    print(f"  Aircraft: {airframe}, burn={burn}, cap={cap}")

    # Jobs
    job_rows = gc.query(
        "MATCH (o:Airport {icao:$frm})<-[:ORIGINATES_AT]-(j:CargoJob)"
        "-[:DESTINED_FOR]->(d:Airport {icao:$to}) "
        "WHERE j.status = 'AVAILABLE' "
        "RETURN j.cargo_type AS cargo_type, j.weight_kg AS weight_kg, "
        "coalesce(j.rate_jitter, 1.0) AS rate_jitter, "
        "coalesce(j.demand_index, 50) AS demand_index",
        {"frm": frm, "to": to}
    )
    print(f"  Jobs found: {len(job_rows)}")
    if not job_rows:
        print(f"  -> FAIL: no jobs for this O-D pair")
        continue

    # Try calculate_revenue
    try:
        o_lat = gc.query("MATCH (a:Airport {icao:$i}) RETURN a.lat AS lat, a.lon AS lon", {"i": frm})[0]
        d_lat = gc.query("MATCH (a:Airport {icao:$i}) RETURN a.lat AS lat, a.lon AS lon", {"i": to})[0]
        dist = haversine_nm(o_lat['lat'], o_lat['lon'], d_lat['lat'], d_lat['lon'])
        origin_cc = origin_ap.get('country_code')
        dest_cc   = dest_ap.get('country_code')
        total_rev = sum(
            calculate_revenue(j['weight_kg'], dist, j['cargo_type'],
                              int(j['demand_index'] or 50), float(j['rate_jitter'] or 1.0),
                              origin_country=origin_cc, dest_country=dest_cc)
            for j in job_rows
        )
        total_w = sum(j['weight_kg'] for j in job_rows)
        print(f"  Revenue: ${total_rev:,.0f}  Weight: {total_w:,.0f} kg")

        profit, costs = calculate_total_profit(
            revenue_usd=total_rev, distance_nm=dist, fuel_burn_kg_hr=burn,
            airframe_icao=airframe, departure_fuel_price_usd_per_kg=origin_ap.get('fuel_price_usd_per_kg') or 0.70,
            origin_airport=origin_ap, dest_airport=dest_ap, payload_kg=total_w,
        )
        print(f"  Profit: ${profit:,.0f}  -> SUCCESS")
    except Exception as e:
        print(f"  -> EXCEPTION: {e}")
        traceback.print_exc()

gc.close()
