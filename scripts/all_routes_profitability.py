"""
Generate comprehensive profitability table for all created flights.
Shows revenue, fuel costs, and profit with new airport-specific pricing.
"""
import sys
import json
sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()

from src.knowledge_graph.graph_client import GraphClient
from src.tools.flight_calculator import estimate_fuel_cost, net_profit

gc = GraphClient.get()

# Query all flights with their cargo jobs
rows = gc.query("""
MATCH (f:Flight)-[:CARRIES]->(j:CargoJob)
MATCH (f)-[:OPERATED_BY]->(ac:Aircraft)
MATCH (f)-[:DEPARTS_FROM]->(orig:Airport)
MATCH (f)-[:ARRIVES_AT]->(dest:Airport)
RETURN f.flight_number AS flight,
       orig.icao AS origin,
       dest.icao AS dest,
       orig.fuel_price_usd_per_kg AS origin_fuel_price,
       f.aircraft_name AS aircraft,
       ac.airframe_icao AS airframe_icao,
       ac.fuel_burn_kg_hr AS fuel_burn_kg_hr,
       f.distance_nm AS distance_nm,
       f.payload_kg AS payload_kg,
       sum(j.revenue_usd) AS total_revenue,
       count(j) AS jobs,
       f.status AS status
ORDER BY f.flight_number
""")

gc.close()

if not rows:
    print("❌ No flights found in database.")
    sys.exit(0)

# Deduplicate by flight (group jobs by flight)
flights_dict = {}
for r in rows:
    flt = r["flight"]
    if flt not in flights_dict:
        flights_dict[flt] = r

flights = list(flights_dict.values())

print("=" * 160)
print("ALL ROUTES — PROFITABILITY WITH AIRPORT-SPECIFIC FUEL PRICES (June 2026)")
print("=" * 160)
print()

hdr = (
    f"{'Flight':<12} {'Route':<12} {'Aircraft':<20} {'NM':>6} {'Payload':>10} "
    f"{'Revenue':>12} {'Fuel $/kg':>10} {'Fuel Cost':>12} {'Net Profit':>12} {'Margin %':>8} {'Jobs':>4}"
)
print(hdr)
print("-" * len(hdr))

total_revenue = 0.0
total_fuel = 0.0
total_profit = 0.0
flight_count = 0

for f in flights:
    flt = f["flight"]
    origin = f["origin"]
    dest = f["dest"]
    aircraft = f["aircraft"]
    airframe = f["airframe_icao"]
    nm = f["distance_nm"] or 0.0
    payload = f["payload_kg"] or 0.0
    revenue = f["total_revenue"] or 0.0
    burn = f["fuel_burn_kg_hr"] or 0
    jobs = f["jobs"] or 0
    
    # Get fuel price from origin airport
    fuel_price = f["origin_fuel_price"]
    if fuel_price is None:
        fuel_price = 0.70  # Fallback
    
    # Calculate costs and profit
    fuel_cost = estimate_fuel_cost(nm, burn, airframe, fuel_price)
    profit, _ = net_profit(revenue, nm, burn, airframe, fuel_price)
    margin = (profit / revenue * 100) if revenue > 0 else 0.0
    
    total_revenue += revenue
    total_fuel += fuel_cost
    total_profit += profit
    flight_count += 1
    
    route = f"{origin}→{dest}"
    print(
        f"{flt:<12} {route:<12} {aircraft:<20} {nm:>6.0f} {payload:>10,.0f} "
        f"${revenue:>11,.0f} ${fuel_price:>9.4f} ${fuel_cost:>11,.0f} ${profit:>11,.0f} "
        f"{margin:>7.1f}% {jobs:>4}"
    )

print("-" * len(hdr))
margin = (total_profit / total_revenue * 100) if total_revenue > 0 else 0.0
print(
    f"{'TOTALS':<12} {'':<12} {'':<20} {'':<6} {'':<10} "
    f"${total_revenue:>11,.0f} {'':<10} ${total_fuel:>11,.0f} ${total_profit:>11,.0f} "
    f"{margin:>7.1f}% {flight_count:>4}"
)
print()
print("=" * 160)
print(f"Summary: {flight_count} flights | Revenue: ${total_revenue:,.0f} | "
      f"Fuel: ${total_fuel:,.0f} ({total_fuel/total_revenue*100:.1f}%) | "
      f"Profit: ${total_profit:,.0f} ({margin:.1f}%)")
