import sys; sys.path.insert(0, '.')
from dotenv import load_dotenv; load_dotenv()
from src.knowledge_graph.graph_client import GraphClient
from src.tools.flight_calculator import haversine_nm, calculate_total_profit, calculate_revenue

gc = GraphClient.get()

pairs = [('ZSPD', 'VHHH'), ('VHHH', 'ZSPD')]

airports = gc.query(
    "MATCH (ap:Airport) WHERE ap.icao IN ['ZSPD','VHHH'] "
    "RETURN ap.icao AS icao, ap.country_code AS cc, "
    "ap.fuel_price_usd_per_kg AS fuel_price, ap.lat AS lat, ap.lon AS lon, "
    "ap.handling_rate_usd_per_kg AS handling_rate_usd_per_kg, "
    "ap.landing_fee_usd_per_tonne_mtow AS landing_fee_usd_per_tonne_mtow, "
    "ap.is_hub AS is_hub"
)
ap_map = {a['icao']: a for a in airports}

for frm, to in pairs:
    print(f"=== {frm} -> {to} ===")

    o_ap = ap_map.get(frm, {})
    d_ap = ap_map.get(to, {})
    dist = haversine_nm(o_ap['lat'], o_ap['lon'], d_ap['lat'], d_ap['lon'])

    # Fetch raw job inputs — revenue recalculated with current yield rates on read
    jobs = gc.query(
        "MATCH (o:Airport {icao:$frm})<-[:ORIGINATES_AT]-(j:CargoJob)"
        "-[:DESTINED_FOR]->(d:Airport {icao:$to}) "
        "WHERE j.status = 'AVAILABLE' "
        "RETURN j.cargo_type AS t, j.weight_kg AS w, "
        "coalesce(j.rate_jitter, 1.0) AS jitter, "
        "coalesce(j.demand_index, 50) AS demand_index "
        "ORDER BY j.weight_kg DESC",
        {"frm": frm, "to": to}
    )

    for j in jobs:
        j['r'] = calculate_revenue(
            weight_kg=j['w'], distance_nm=dist, cargo_type=j['t'],
            demand_index=int(j['demand_index']), rate_jitter=float(j['jitter']),
            origin_country=o_ap.get('cc'), dest_country=d_ap.get('cc'),
        )

    total_w = sum(x['w'] for x in jobs)
    total_r = sum(x['r'] for x in jobs)
    print(f"  Jobs: {len(jobs)}, total weight: {total_w:,.0f} kg, total revenue: ${total_r:,.0f}")
    for j in jobs:
        print(f"    {j['t']:<25} {j['w']:>8,.0f} kg  ${j['r']:>10,.0f}  => ${j['r']/j['w']:.2f}/kg")

    ac = gc.query(
        "MATCH (ac:Aircraft)-[:STATIONED_AT]->(ap:Airport {icao:$icao}) "
        "WHERE ac.status = 'active' "
        "RETURN ac.name AS n, ac.airframe_icao AS a, "
        "ac.fuel_burn_kg_hr AS b, ac.max_cargo_weight_kg AS p LIMIT 1",
        {"icao": frm}
    )
    if ac:
        row = ac[0]
        print(f"  Aircraft: {row['n']} ({row['a']}), burn: {row['b']} kg/hr, max payload: {row['p']:,} kg")

        print(f"  Distance: {dist:.0f} nm")

        profit, costs = calculate_total_profit(
            revenue_usd=total_r,
            distance_nm=dist,
            fuel_burn_kg_hr=row['b'],
            airframe_icao=row['a'],
            departure_fuel_price_usd_per_kg=o_ap.get('fuel_price') or 0.70,
            origin_airport=o_ap,
            dest_airport=d_ap,
            payload_kg=total_w,
        )
        print(f"  Revenue:  ${total_r:>10,.0f}")
        for k, v in costs.items():
            if k != 'total':
                print(f"    {k:<30} ${v:>8,.0f}")
        print(f"  Total opex:           ${costs['total']:>10,.0f}")
        margin = (profit / total_r * 100) if total_r > 0 else float('nan')
        print(f"  Net profit:           ${profit:>10,.0f}  ({margin:.1f}% margin)")
    print()

gc.close()
