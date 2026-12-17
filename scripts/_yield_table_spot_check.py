"""Spot-check the new distance-tiered yield against real-world benchmarks."""
import sys; sys.path.insert(0, '.')
from src.tools.flight_calculator import calculate_revenue, haversine_nm

routes = [
    ('ESSA->LTFJ', 'SE', 'TR', 59.65, 17.92, 40.90, 29.31,  '$66k-$79k EU-EU ~2230km'),
    ('EGNX->KLAX', 'GB', 'US', 52.83, -1.33, 33.94,-118.41, '$145k-$185k EU-US ~8700km'),
    ('ZSPD->VTBS', 'CN', 'TH', 31.14,121.80, 13.68, 100.75, '$44k-$66k AS-AS ~3000km'),
    ('NZAA->YMML', 'NZ', 'AU',-37.01,174.79,-37.67, 144.84, '$73k-$99k NZ-NZ ~2200km'),
    ('EGNX->NZAA', 'GB', 'NZ', 52.83, -1.33,-37.01, 174.79, '$244k-$297k EU-NZ ~18700km'),
    ('EGNX->ZSPD', 'GB', 'CN', 52.83, -1.33, 31.14, 121.80, '$139k-$198k EU-AS ~9200km'),
]
weight_kg = 66_000
print()
print(f"{'Route':<14} {'km':>6}  yield/kg    revenue (66t)   real-world ref")
print('-' * 78)
for label, oc, dc, la1, lo1, la2, lo2, ref in routes:
    nm = haversine_nm(la1, lo1, la2, lo2)
    km = nm * 1.852
    rev = calculate_revenue(weight_kg, nm, 'general_freight', 60,
                            origin_country=oc, dest_country=dc)
    y = rev / weight_kg
    print(f'{label:<14} {km:>6,.0f}  ${y:.3f}/kg  ${rev:>11,.0f}    [{ref}]')
print()
