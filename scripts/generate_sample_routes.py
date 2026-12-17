"""
Generate sample routes table based on realistic European operations.
Shows profitability with new airport-specific fuel prices.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.tools.flight_calculator import (
    haversine_nm, calculate_revenue, estimate_fuel_cost, net_profit
)

# Load airport and aircraft data
with open("data/airports.json", "r", encoding="utf-8") as f:
    airport_data = json.load(f)
with open("data/fleet.json", "r", encoding="utf-8") as f:
    fleet_data = json.load(f)

ap_map = {ap["icao"]: ap for ap in airport_data["airports"]}
ac_map = {ac["name"]: ac for ac in fleet_data["fleet"]}

# Sample realistic routes with aircraft and cargo
sample_routes = [
    # Europe regional
    ("NWC-001", "EGNX", "EGPH", "MD11 EU 1", 12000, "pharmaceuticals"),
    ("NWC-002", "EGNX", "EDDK", "B77F EU 1", 25000, "general_freight"),
    ("NWC-003", "EGNX", "EKCH", "B77F EU 2", 25000, "dangerous_goods"),
    ("NWC-004", "EGNX", "LFBO", "B77F EU 3", 14000, "perishables"),
    ("NWC-005", "EGNX", "LGAV", "MD11 EU 2", 28000, "general_freight"),
    ("NWC-006", "EGNX", "LTFJ", "B77F EU 4", 25789, "express"),
    
    # Intra-Europe cross-trades
    ("NWC-007", "EGPH", "EDDK", "B77F EU 5", 20000, "general_freight"),
    ("NWC-008", "EDDK", "LFBO", "B77F EU 6", 15000, "perishables"),
    ("NWC-009", "LFBO", "LGAV", "MD11 EU 3", 22000, "pharmaceuticals"),
    
    # Oceania feeder
    ("NWC-010", "YSSY", "NZAA", "B77F AP 1", 20000, "general_freight"),
    ("NWC-011", "NZAA", "NZCH", "B77F AP 2", 18000, "general_freight"),
]

print("=" * 170)
print("SAMPLE GENERATED ROUTES — PROFITABILITY WITH AIRPORT-SPECIFIC FUEL PRICES (June 2026)")
print("=" * 170)
print()

hdr = (
    f"{'Flight':<12} {'Route':<12} {'Aircraft':<20} {'Cargo Type':<16} {'NM':>6} {'Payload':>10} "
    f"{'Revenue':>12} {'Fuel $/kg':>10} {'Fuel Cost':>12} {'Net Profit':>12} {'Margin %':>8}"
)
print(hdr)
print("-" * len(hdr))

total_revenue = 0.0
total_fuel = 0.0
total_profit = 0.0

for flt, orig, dest, ac_name, payload_kg, cargo_type in sample_routes:
    orig_ap = ap_map.get(orig, {})
    dest_ap = ap_map.get(dest, {})
    ac = ac_map.get(ac_name, {})
    
    if not orig_ap or not dest_ap or not ac:
        continue
    
    # Calculate distance
    nm = haversine_nm(orig_ap["lat"], orig_ap["lon"], dest_ap["lat"], dest_ap["lon"])
    
    # Calculate revenue (demand_index=60 baseline, no seasonal/jitter)
    revenue = calculate_revenue(payload_kg, nm, cargo_type, 60)
    
    # Calculate fuel cost with airport-specific price
    fuel_price = orig_ap.get("fuel_price_usd_per_kg", 0.70)
    burn = ac.get("fuel_burn_kg_hr", 6850)
    airframe = ac.get("airframe", "B77L")
    fuel_cost = estimate_fuel_cost(nm, burn, airframe, fuel_price)
    
    # Calculate profit
    profit, _ = net_profit(revenue, nm, burn, airframe, fuel_price)
    margin = (profit / revenue * 100) if revenue > 0 else 0.0
    
    total_revenue += revenue
    total_fuel += fuel_cost
    total_profit += profit
    
    route = f"{orig}→{dest}"
    print(
        f"{flt:<12} {route:<12} {ac_name:<20} {cargo_type:<16} {nm:>6.0f} {payload_kg:>10,.0f} "
        f"${revenue:>11,.0f} ${fuel_price:>9.4f} ${fuel_cost:>11,.0f} ${profit:>11,.0f} "
        f"{margin:>7.1f}%"
    )

print("-" * len(hdr))
margin = (total_profit / total_revenue * 100) if total_revenue > 0 else 0.0
print(
    f"{'TOTALS':<12} {'':<12} {'':<20} {'':<16} {'':<6} {'':<10} "
    f"${total_revenue:>11,.0f} {'':<10} ${total_fuel:>11,.0f} ${total_profit:>11,.0f} "
    f"{margin:>7.1f}%"
)
print()
print("=" * 170)
print(f"Summary: {len(sample_routes)} flights | Revenue: ${total_revenue:,.0f} | "
      f"Fuel: ${total_fuel:,.0f} ({total_fuel/total_revenue*100:.1f}%) | "
      f"Profit: ${total_profit:,.0f} ({margin:.1f}% margin)")
