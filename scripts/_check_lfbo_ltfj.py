"""Debug LFBO<->LTFJ route economics from Neo4j directly."""
import sys; sys.path.insert(0, '.')
from dotenv import load_dotenv; load_dotenv()
from src.knowledge_graph.graph_client import GraphClient
from src.tools.flight_calculator import haversine_nm, calculate_revenue, calculate_total_profit

gc = GraphClient.get()

PAIRS = [('EDDP', 'EPWA'), ('EPWA', 'EDDP')]

# ── Raw job data (what is stored in DB) ──────────────────────────────────────
for frm, to in PAIRS:
    print(f'\n=== RAW JOBS {frm} -> {to} ===')
    rows = gc.query(
        "MATCH (o:Airport {icao:$f})<-[:ORIGINATES_AT]-(j:CargoJob)"
        "-[:DESTINED_FOR]->(d:Airport {icao:$t}) "
        "WHERE j.status = 'AVAILABLE' "
        "RETURN j.cargo_type AS t, j.weight_kg AS w, j.rate_jitter AS jitter, "
        "j.demand_index AS di, j.created_at AS created",
        {'f': frm, 't': to}
    )
    for r in rows:
        print(f"  {r['t']:<25} w={float(r['w']):>8,.0f}  jitter={r['jitter']}  di={r['di']}  created={str(r['created'])[:19]}")

print()
print('=' * 60)

for frm, to in PAIRS:
    print(f"\n{'='*60}")
    print(f"  {frm} -> {to}")
    print(f"{'='*60}")

    # Airport info
    aps = gc.query(
        "MATCH (a:Airport) WHERE a.icao IN [$f, $t] "
        "RETURN a.icao AS icao, a.country_code AS cc, a.lat AS lat, a.lon AS lon, "
        "a.fuel_price_usd_per_kg AS fuel, a.handling_rate_usd_per_kg AS handling, "
        "a.landing_fee_usd_per_tonne_mtow AS landing_fee, a.cargo_demand_index AS demand",
        {"f": frm, "t": to}
    )
    ap_map = {a['icao']: a for a in aps}
    o = ap_map.get(frm, {})
    d = ap_map.get(to, {})
    dist_nm = haversine_nm(o['lat'], o['lon'], d['lat'], d['lon'])
    dist_km = dist_nm * 1.852
    print(f"  Distance: {dist_nm:.0f} nm / {dist_km:.0f} km")
    print(f"  Origin CC: {o.get('cc')}  Dest CC: {d.get('cc')}")
    print(f"  Origin fuel: ${o.get('fuel', 0):.3f}/kg  Dest fuel: ${d.get('fuel', 0):.3f}/kg")
    print(f"  Handling: ${o.get('handling', 0):.3f}/kg  Landing fee: ${o.get('landing_fee', 0):.2f}/t MTOW")

    # Aircraft stationed at origin
    ac_rows = gc.query(
        "MATCH (ac:Aircraft)-[:STATIONED_AT]->(ap:Airport {icao: $icao}) "
        "WHERE ac.status = 'active' "
        "RETURN ac.name AS name, ac.airframe_icao AS airframe, "
        "ac.fuel_burn_kg_hr AS burn, ac.max_cargo_weight_kg AS max_payload, "
        "ac.mtow_tonnes AS mtow",
        {"icao": frm}
    )
    if ac_rows:
        ac = ac_rows[0]
        print(f"  Aircraft: {ac['name']} ({ac['airframe']})  burn={ac['burn']} kg/hr  max_payload={ac['max_payload']:,} kg")
    else:
        print(f"  Aircraft: NONE stationed at {frm}")
        ac = None

    # Cargo jobs (using relationship pattern, same as web/app.py)
    jobs = gc.query(
        "MATCH (o:Airport {icao: $f})<-[:ORIGINATES_AT]-(j:CargoJob)"
        "-[:DESTINED_FOR]->(d:Airport {icao: $t}) "
        "WHERE j.status = 'AVAILABLE' "
        "RETURN j.cargo_type AS t, j.weight_kg AS w, "
        "coalesce(j.rate_jitter, 1.0) AS jitter, coalesce(j.demand_index, 50) AS di",
        {"f": frm, "t": to}
    )
    print(f"  Jobs: {len(jobs)}")
    total_weight = 0
    total_revenue = 0
    for j in jobs:
        rev = calculate_revenue(
            weight_kg=float(j['w']), distance_nm=dist_nm, cargo_type=j['t'],
            demand_index=int(j['di'] or 50), rate_jitter=float(j['jitter'] or 1.0),
            origin_country=o.get('cc'), dest_country=d.get('cc')
        )
        total_weight += float(j['w'])
        total_revenue += rev
        print(f"    {j['t']:<25} {float(j['w']):>8,.0f} kg  ${rev:>10,.0f}  (${rev/float(j['w']):.2f}/kg)")

    # ── Apply aircraft payload cap (mirrors web/app.py logic) ─────────────────
    max_payload_kg = float(ac['max_payload']) if ac and ac.get('max_payload') else float('inf')
    if total_weight > max_payload_kg:
        scale = max_payload_kg / total_weight
        print(f"  RAW total:    {total_weight:>10,.0f} kg  ${total_revenue:>10,.0f}  (OVERLOADED)")
        total_revenue = total_revenue * scale
        total_weight  = max_payload_kg
        print(f"  CAPPED total: {total_weight:>10,.0f} kg  ${total_revenue:>10,.0f}  (scale={scale:.3f})")
    else:
        print(f"  Total weight: {total_weight:,.0f} kg  Total revenue: ${total_revenue:,.0f}")
    if max_payload_kg < float('inf'):
        print(f"  Utilisation:  {total_weight / max_payload_kg * 100:.1f}%")

    if ac and total_weight > 0:
        profit_usd, costs = calculate_total_profit(
            revenue_usd=total_revenue,
            distance_nm=dist_nm,
            fuel_burn_kg_hr=ac['burn'],
            airframe_icao=ac['airframe'],
            departure_fuel_price_usd_per_kg=o.get('fuel') or 0.70,
            origin_airport=o,
            dest_airport=d,
            payload_kg=total_weight,
        )
        opex = total_revenue - profit_usd
        margin = (profit_usd / total_revenue * 100) if total_revenue > 0 else 0
        print(f"  Revenue:  ${total_revenue:>10,.0f}")
        print(f"  OpEx:     ${opex:>10,.0f}")
        print(f"    Fuel:   ${costs.get('fuel', 0):>10,.0f}")
        print(f"    Crew:   ${costs.get('crew', 0):>10,.0f}")
        print(f"    Maint:  ${costs.get('maintenance', 0):>10,.0f}")
        print(f"    Fees:   ${costs.get('fees', 0):>10,.0f}")
        print(f"  Profit:   ${profit_usd:>10,.0f}  (margin {margin:.1f}%)")

gc.close()
