"""Revenue estimate for ESSA->LTFJ, 66 tonnes: current vs proposed fix vs real world."""
import math

ESSA_lat, ESSA_lon = 59.6519, 17.9186
LTFJ_lat, LTFJ_lon = 40.8986, 29.3093
R_NM = 3440.065

phi1 = math.radians(ESSA_lat)
phi2 = math.radians(LTFJ_lat)
dphi = math.radians(LTFJ_lat - ESSA_lat)
dlam = math.radians(LTFJ_lon - ESSA_lon)
a = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlam/2)**2
dist_nm = round(2 * R_NM * math.asin(math.sqrt(a)), 1)
dist_km = round(dist_nm * 1.852, 0)
print(f"ESSA -> LTFJ:  {dist_nm} nm  ({dist_km:.0f} km)")
print()

weight_kg = 66_000

# --- CURRENT MODEL ---
base_yield  = 2.50
PREM_RATE   = 0.00032
CAP_NM      = 1500.0
capped      = min(dist_nm, CAP_NM)
yield_curr  = base_yield * (1.0 + PREM_RATE * capped)
rev_curr    = weight_kg * yield_curr
print("=== CURRENT MODEL ===")
print(f"  base yield (EU-EU) : ${base_yield:.2f}/kg")
print(f"  distance premium   : ${base_yield * PREM_RATE * capped:.3f}/kg")
print(f"  effective yield    : ${yield_curr:.3f}/kg")
print(f"  revenue (66t)      : ${rev_curr:,.0f}")
print()

# --- PROPOSED DISTANCE-TIERED MODEL ---
def distance_yield_eueu(km):
    """Distance-tiered yield for intra-EU routes (general_freight baseline)."""
    if km < 1500:
        return 0.80
    elif km < 4000:
        # linear ramp $0.80 -> $1.60 over 2,500 km band
        return 0.80 + (km - 1500) / 2500.0 * 0.80
    else:
        return 1.60   # EU geography caps here; no EU-EU route > 4000 km

yield_fixed = distance_yield_eueu(dist_km)
rev_fixed   = weight_kg * yield_fixed
print("=== PROPOSED DISTANCE-TIERED MODEL ===")
print(f"  distance band      : 1500-4000 km")
print(f"  interpolated yield : ${yield_fixed:.3f}/kg")
print(f"  revenue (66t)      : ${rev_fixed:,.0f}")
print()

# --- REAL WORLD REFERENCE ---
print("=== REAL-WORLD REFERENCE (Xeneta/IATA spot, 2024) ===")
print(f"  Stockholm-Istanbul general freight, all-in (base + surcharges):")
for r in [0.80, 1.00, 1.20, 1.40]:
    print(f"    @ ${r:.2f}/kg  ->  ${weight_kg * r:,.0f}")
print()

print(f"Conclusion:")
print(f"  Current model yield : ${yield_curr:.2f}/kg  (revenue ${rev_curr:,.0f})")
print(f"  Fixed model yield   : ${yield_fixed:.2f}/kg  (revenue ${rev_fixed:,.0f})")
print(f"  Real market         : ~$1.00-1.20/kg  (revenue ~$66,000-$79,200)")
print(f"  Overstatement factor: {yield_curr:.1f}x current vs real")
