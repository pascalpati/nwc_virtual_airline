"""
Yield-vs-distance table for every NWC region pair, in 500 km increments.
Anchored to 2024 Xeneta/IATA spot rates; linear interpolation between anchors.
Distance as rows, region pairs as columns.
"""

# Anchors: (km, yield_$/kg).  Linear interpolation between; — outside range.
PAIRS = [
    # label          anchors (km, $/kg)
    ("US↔US",   [(500, 0.70), (1000, 0.90), (2000, 1.15), (3000, 1.35), (4500, 1.50)]),
    ("EU↔EU",   [(500, 0.70), (1000, 0.90), (2000, 1.05), (3000, 1.20), (3500, 1.30)]),
    ("AS↔AS",   [(500, 0.65), (1000, 0.82), (2000, 1.00), (3000, 1.15), (5000, 1.30)]),
    ("NZ↔NZ",   [(200, 1.10), (700,  1.40), (1500, 1.70), (2500, 1.90)]),
    ("US↔EU",   [(5500, 2.20), (6500, 2.45), (7500, 2.65), (8500, 2.80)]),
    ("US↔AS",   [(9000, 2.10), (10500, 2.40), (12000, 2.65), (13500, 2.80)]),
    ("US↔NZ",   [(9000, 2.40), (11000, 2.65), (13000, 2.80), (14000, 2.90)]),
    ("EU↔AS",   [(6000, 2.10), (8000, 2.60), (10000, 3.00), (11500, 3.30)]),
    ("EU↔NZ",   [(16000, 3.40), (18000, 3.70), (20000, 3.90), (22000, 4.10)]),
    ("AS↔NZ",   [(4000, 1.70), (6000, 2.10), (8000, 2.40), (10000, 2.65)]),
]


def interp(anchors, km):
    xs = [a[0] for a in anchors]
    ys = [a[1] for a in anchors]
    if km < xs[0] or km > xs[-1]:
        return None
    for i in range(len(xs) - 1):
        if xs[i] <= km <= xs[i + 1]:
            t = (km - xs[i]) / (xs[i + 1] - xs[i])
            return ys[i] + t * (ys[i + 1] - ys[i])
    return None


# ── Build rows: 500 km to 22 000 km in 500 km steps ──────────────────────────
STEP   = 500
MAX_KM = 22_000
distances = list(range(STEP, MAX_KM + STEP, STEP))

# Only print rows where at least one pair has a value
COL_W   = 8
DIST_W  = 8
labels  = [p[0] for p in PAIRS]
anchors = [p[1] for p in PAIRS]

header = f"{'km':>{DIST_W}}" + "".join(f"{l:>{COL_W}}" for l in labels)
sep    = "-" * len(header)

print()
print("  Yield ($/kg) — general_freight baseline, 500 km increments")
print("  AS = Asia,  NZ = NZ/AU  |  — = no routes at this distance")
print()
print(header)
print(sep)

prev_has_data = False
for km in distances:
    cells = [interp(a, km) for a in anchors]
    has_data = any(c is not None for c in cells)
    if not has_data:
        continue
    # Print a blank separator row between distance bands where coverage changes
    if prev_has_data is False:
        pass  # first data row, no separator needed
    row = f"{km:>{DIST_W}}"
    for v in cells:
        row += f"{'$'+f'{v:.2f}' if v is not None else '—':>{COL_W}}"
    print(row)
    prev_has_data = True

print(sep)
print()
print("Type multipliers on top of these base yields:")
print("  pharma 2.50×  |  dg 2.00×  |  perishables 1.75×  |  outsize 1.50×")
print("  express 1.40× |  ecomm 1.20×  |  auto 1.10×  |  general 1.00×  |  mail 0.80×")
