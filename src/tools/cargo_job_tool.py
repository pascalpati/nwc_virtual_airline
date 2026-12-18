"""
cargo_job_tool.py — Cargo job generation engine for the NWC network.

Implements all rules from cargo_job_generation.yaml including:
  - Log-normal weight distribution anchored to annual_cargo_tonnes
  - Volume derived from cargo-type density (physically plausible)
  - Demand index jitter ±15% per cycle
  - Time-of-day multipliers (morning express peak, night postal-only)
  - Day-of-week multipliers (weekday vs weekend skeleton ops)
  - Seasonal uplift: Christmas, Black Friday, Easter, Summer, Winter,
    Halloween, Valentine's Day, Back-to-School, Chinese New Year
  - Surge events (low-probability large shipments at hub airports)
  - Revenue market-rate jitter ±5%
  - Type-based expiry windows (12h perishables → 96h outsize)

Usage:
    from src.tools.cargo_job_tool import run_cycle
    summary = run_cycle(gc)
"""

from __future__ import annotations
import math, random, uuid, logging
from datetime import datetime, timedelta, timezone, date
from typing import Optional

from src.knowledge_graph.graph_client import GraphClient
from src.knowledge_graph import relationships as R
from src.knowledge_graph.schema import Labels, CargoJobNode
from src.tools.flight_calculator import (
    haversine_nm, calculate_revenue, TYPE_MULTIPLIERS,
)

log = logging.getLogger(__name__)

# ── Cargo type specs ──────────────────────────────────────────────────────────

WEIGHT_RANGES: dict[str, tuple[float, float]] = {
    # Each job represents a consolidated freight booking (GSSA / freight forwarder block).
    # Ranges calibrated so 2–3 jobs per O-D pair reach widebody break-even weight.
    # Target: 15,000–40,000 kg per O-D pair for profitable MD-11/B777 operations.
    "general_freight":   (3_000,   40_000),  # full/partial ULD container blocks
    "express_courier":   (500,     12_000),  # integrator batches (keep smaller)
    "mail_postal":       (50,       2_000),  # mail bags — unchanged
    "perishables":       (2_000,   25_000),  # multi-reefer pallet consignments
    "fresh_salmon":      (2_000,   20_000),  # iced boxes of gutted salmon, one farm's harvest
    "pharmaceuticals":   (200,      8_000),  # clinical-grade lots — keep controlled
    "ecommerce":         (500,     15_000),  # parcel batches for e-fulfilment centres
    "automotive_parts":  (5_000,   45_000),  # JIT production line shipments
    "outsize_heavy":     (8_000,   60_000),  # charter-level / project cargo
    "dangerous_goods":   (500,     15_000),  # regulatory lot sizes, slightly larger
}

# Density ranges in kg/m³ — volume = weight / uniform(min, max)
DENSITY_KG_M3: dict[str, tuple[float, float]] = {
    "general_freight":   (150, 250),
    "express_courier":   (60,  120),
    "mail_postal":       (50,  100),
    "perishables":       (200, 400),
    "fresh_salmon":      (250, 400),
    "pharmaceuticals":   (100, 200),
    "ecommerce":         (80,  150),
    "automotive_parts":  (200, 500),
    "outsize_heavy":     (300, 500),
    "dangerous_goods":   (100, 300),
}

EXPIRY_HOURS: dict[str, int] = {
    # Windows calibrated to a 3-day (72h) generation cycle.
    # Perishables and pharmaceuticals remain short — realistic urgency, must fly promptly.
    # General freight and above survive at least one full inter-cycle gap (72–168h).
    "perishables":       12,   # urgent — expire same day regardless of cycle
    "fresh_salmon":      24,   # sold fresh: flown within a day of packing
    "pharmaceuticals":   48,   # time-sensitive but not instant
    "express_courier":   48,   # 2 days — still express, survives one missed cycle
    "general_freight":   96,   # 4 days — standard dwell before rejection
    "ecommerce":         96,   # 4 days
    "automotive_parts": 120,   # 5 days — heavy/complex, slower to re-book
    "dangerous_goods":   96,   # 4 days — regulatory limits but not perishable-urgent
    "mail_postal":      120,   # 5 days — postal SLAs allow some buffer
    "outsize_heavy":    168,   # 7 days — charter-level cargo, long booking window
}

MINIMUM_POOL_SIZE: dict[str, int] = {
    "hub":          10,
    "nz_hub":        4,
    "focus_city":    5,
    "transit":       3,
    "postal_route":  1,
}

# P(surge event) per 6-hour cycle per airport
SURGE_PROB: dict[str, float] = {
    "hub":          0.08,
    "nz_hub":       0.05,
    "focus_city":   0.03,
    "transit":      0.02,
    "postal_route": 0.00,
}

# ── Time-of-day blocks (UTC hour) ─────────────────────────────────────────────
# (start_hour, end_hour_excl, multiplier, allowed_types_or_None_means_all)
TIME_BLOCKS: list[tuple[int, int, float, Optional[set[str]]]] = [
    (6,  10, 1.30, None),                  # morning express peak
    (10, 16, 1.00, None),                  # standard daytime
    (16, 20, 1.15, None),                  # afternoon ecommerce wave
    (20, 24, 0.75, {"mail_postal"}),       # night — postal only
    (0,   6, 0.75, {"mail_postal"}),       # pre-dawn — postal only
]

# ── Day-of-week multipliers (0=Mon … 6=Sun) ───────────────────────────────────
DAY_MULTIPLIERS: dict[int, float] = {
    0: 1.00, 1: 1.00, 2: 1.00, 3: 1.00,   # Mon–Thu full ops
    4: 0.85,                                # Fri tail-off
    5: 0.60, 6: 0.60,                      # Sat–Sun skeleton
}

# ── Seasonal period helpers ───────────────────────────────────────────────────

def _in_fixed_range(d: date, m1: int, d1: int, m2: int, d2: int) -> bool:
    """True if date falls in [m1/d1 … m2/d2], handles year-wrap."""
    if m2 < m1 or (m2 == m1 and d2 < d1):    # wraps across Jan 1
        return d >= date(d.year, m1, d1) or d <= date(d.year, m2, d2)
    return date(d.year, m1, d1) <= d <= date(d.year, m2, d2)


def _easter_sunday(year: int) -> date:
    """Anonymous Gregorian algorithm for Easter Sunday."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return date(year, month, day)



# ── Seasonal periods ──────────────────────────────────────────────────────────
# Each entry: name, check(date)->bool, type_multipliers, optional region filter.
# Multipliers stack multiplicatively; values < 1 suppress demand.

SEASONS: list[dict] = [
    {
        "name": "christmas",
        "check": lambda d: _in_fixed_range(d, 12, 15, 1, 5),
        "multipliers": {
            "ecommerce":        1.40,
            "express_courier":  1.35,
            "mail_postal":      1.30,
            "perishables":      1.20,
            "general_freight":  1.10,
        },
    },
    {
        "name": "black_friday",
        "check": lambda d: _in_fixed_range(d, 11, 22, 12, 2),
        "multipliers": {
            "ecommerce":        1.50,
            "express_courier":  1.45,
            "general_freight":  1.20,
        },
    },
    {
        "name": "easter",
        "check": lambda d: abs((d - _easter_sunday(d.year)).days) <= 2,
        "multipliers": {
            "perishables":      1.25,
            "mail_postal":      1.15,
            "general_freight":  1.05,
        },
    },
    {
        "name": "summer",
        "check": lambda d: _in_fixed_range(d, 6, 15, 8, 31),
        "multipliers": {
            "perishables":      1.30,
            "pharmaceuticals":  1.10,
            "automotive_parts": 1.10,
            "general_freight":  1.05,
        },
    },
    {
        "name": "winter",
        "check": lambda d: (
            _in_fixed_range(d, 12, 1, 12, 14)
            or _in_fixed_range(d, 1, 6, 2, 14)
        ),
        "multipliers": {
            "general_freight":  1.15,
            "dangerous_goods":  1.10,
            "automotive_parts": 1.05,
        },
    },
    {
        "name": "halloween",
        "check": lambda d: _in_fixed_range(d, 10, 20, 11, 1),
        "multipliers": {
            "ecommerce":        1.20,
            "mail_postal":      1.15,
            "general_freight":  1.05,
        },
    },
    {
        "name": "valentines",
        "check": lambda d: _in_fixed_range(d, 2, 7, 2, 14),
        "multipliers": {
            "perishables":      1.30,
            "express_courier":  1.20,
        },
    },
    {
        "name": "back_to_school",
        "check": lambda d: _in_fixed_range(d, 8, 15, 9, 15),
        "multipliers": {
            "ecommerce":        1.20,
            "general_freight":  1.10,
        },
    },
    {
        "name": "chinese_new_year",
        "check": lambda d: _in_fixed_range(d, 1, 20, 2, 5),
        "multipliers": {
            "general_freight":  0.60,
            "automotive_parts": 0.50,
        },
        "regions": {"Asia"},
    },
]


# ── Multiplier functions ──────────────────────────────────────────────────────

def get_seasonal_multiplier(
    cargo_type: str, dt: datetime, airport_region: str = ""
) -> float:
    """Combined seasonal multiplier for a cargo type on a given datetime."""
    d = dt.date()
    combined = 1.0
    for season in SEASONS:
        if not season["check"](d):
            continue
        if "regions" in season and airport_region not in season["regions"]:
            continue
        combined *= season["multipliers"].get(cargo_type, 1.0)
    return combined


def get_time_multiplier(cargo_type: str, dt: datetime) -> float:
    """Time-of-day multiplier; returns 0.0 to suppress type during quiet hours."""
    h = dt.hour
    for start, end, mult, allowed in TIME_BLOCKS:
        in_block = (start <= h < end) if start < end else (h >= start or h < end)
        if in_block:
            if allowed is not None and cargo_type not in allowed:
                return 0.0
            return mult
    return 1.0


def get_day_multiplier(dt: datetime) -> float:
    """Day-of-week demand multiplier."""
    return DAY_MULTIPLIERS[dt.weekday()]



# ── Graph query helpers ───────────────────────────────────────────────────────

_AIRPORT_FIELDS = (
    "{a}.icao AS icao, {a}.name AS name, {a}.region AS region, "
    "{a}.country_code AS country_code, "
    "{a}.lat AS lat, {a}.lon AS lon, {a}.node_role AS node_role, "
    "{a}.cargo_demand_index AS cargo_demand_index, "
    "{a}.annual_cargo_tonnes AS annual_cargo_tonnes, "
    "{a}.typical_cargo_types AS typical_cargo_types, "
    "{a}.cargo_terminal AS cargo_terminal, "
    "{a}.dangerous_goods AS dangerous_goods, "
    "{a}.cold_chain AS cold_chain, "
    "{a}.max_acft_code AS max_acft_code, "
    "{a}.fuel_price_usd_per_kg AS fuel_price_usd_per_kg, "
    "{a}.landing_fee_usd_per_tonne_mtow AS landing_fee_usd_per_tonne_mtow, "
    "{a}.handling_rate_usd_per_kg AS handling_rate_usd_per_kg, "
    "{a}.is_hub AS is_hub, "
    "{a}.elevation_ft AS elevation_ft, {a}.longest_runway_ft AS longest_runway_ft, "
    "{a}.monthly_max_temp_c AS monthly_max_temp_c, {a}.terrain_limited AS terrain_limited"
)


def get_route_origins(gc: GraphClient) -> list[dict]:
    """Airports with at least one scheduled departure (outgoing CONNECTS edge).

    The route network comes from data/routes.json via seed_graph.py, so any
    scheduled route can originate cargo — no aircraft needs to be based there.
    """
    return gc.query(
        "MATCH (ap:Airport)-[:CONNECTS]->(:Airport) "
        "RETURN DISTINCT " + _AIRPORT_FIELDS.format(a="ap")
    )


def get_route_destinations(gc: GraphClient, origin: dict) -> list[dict]:
    """Airports the origin has a scheduled route to (CONNECTS edges)."""
    return gc.query(
        "MATCH (:Airport {icao:$icao})-[:CONNECTS]->(d:Airport) "
        "RETURN DISTINCT " + _AIRPORT_FIELDS.format(a="d"),
        {"icao": origin["icao"]},
    )


# ── Job generation core ───────────────────────────────────────────────────────

def cargo_type_weights(airport: dict) -> tuple[list[str], list[int]]:
    """Cargo types an airport can generate and their selection weights.

    Respects the airport's hard constraints; the first-listed type is the most
    likely.  Shared by job generation and the route-viability check
    (src/tools/payload_range.py) so both see the same cargo mix.
    """
    types: list[str] = list(airport.get("typical_cargo_types") or [])
    if not types:
        return ["mail_postal"], [1]

    # Airport hard constraints
    if not airport.get("cargo_terminal"):
        types = [t for t in types if t == "mail_postal"]
    if not airport.get("dangerous_goods"):
        types = [t for t in types if t != "dangerous_goods"]
    if not airport.get("cold_chain"):
        types = [t for t in types if t not in ("perishables", "fresh_salmon", "pharmaceuticals")]

    # NOTE: Time-of-day multipliers reduce the JOB COUNT (via calculate_job_count)
    # but do NOT suppress cargo types here.  Freight bookings happen globally across
    # time zones 24/7; generating only mail_postal at night is wrong for a sim that
    # runs cycles on a fixed schedule regardless of the operator's local time.

    if not types:
        return ["mail_postal"], [1]

    # Position-weighted: first-listed type has highest probability
    n = len(types)
    return types, [n - i for i in range(n)]


def _pick_cargo_type(airport: dict, dt: datetime) -> Optional[str]:
    """Weighted cargo type selection respecting airport constraints."""
    types, weights = cargo_type_weights(airport)
    return random.choices(types, weights=weights, k=1)[0]


def _generate_weight_volume(
    cargo_type: str,
    annual_tonnes: Optional[float],
) -> tuple[float, float]:
    """
    Weight from log-normal anchored to annual_cargo_tonnes / 8760 (hourly mean).
    Volume derived from cargo-type density for physical plausibility.
    """
    w_min, w_max = WEIGHT_RANGES[cargo_type]

    if annual_tonnes:
        mean_kg = (annual_tonnes * 1_000) / 8_760
        sigma_kg = 0.6 * mean_kg
    else:
        mean_kg = (w_min + w_max) / 4.0
        sigma_kg = 0.4 * mean_kg

    # Log-normal parameters
    mu = math.log(mean_kg ** 2 / math.sqrt(mean_kg ** 2 + sigma_kg ** 2))
    sig = math.sqrt(math.log(1 + (sigma_kg / mean_kg) ** 2))

    weight = random.lognormvariate(mu, sig)
    weight = round(max(w_min, min(w_max, weight)), 1)

    d_min, d_max = DENSITY_KG_M3[cargo_type]
    volume = round(weight / random.uniform(d_min, d_max), 2)

    return weight, volume


def calculate_job_count(airport: dict, dt: datetime) -> int:
    """Jobs to spawn for this airport in one 6-hour cycle."""
    demand_index = airport.get("cargo_demand_index") or 50
    node_role    = airport.get("node_role", "focus_city")

    base = round(demand_index / 10)
    base = max(1, min(15, base))

    if node_role == "hub":
        base = round(base * 1.25)
    if node_role == "nz_hub":
        base = min(base, 4)
    if node_role == "postal_route":
        base = min(base, 2)

    jitter    = random.uniform(0.85, 1.15)          # demand index noise ±15%
    time_mult = max(get_time_multiplier("general_freight", dt), 0.5)
    day_mult  = get_day_multiplier(dt)

    return max(1, round(base * jitter * time_mult * day_mult))


def generate_single_job(
    origin: dict,
    dest: dict,
    dt: datetime,
    cargo_override: Optional[str] = None,
    max_weight_kg: Optional[float] = None,
    run_id: Optional[str] = None,
) -> Optional[dict]:
    """Generate one cargo job with full randomisation stack.

    Distance is calculated from lat/lon — no CONNECTS edge required.

    Args:
        cargo_override: Force a specific cargo type.
        max_weight_kg:  Cap weight to an aircraft payload limit.
    """
    if cargo_override:
        cargo_type = cargo_override
    else:
        cargo_type = _pick_cargo_type(origin, dt)
        if not cargo_type:
            return None
        # Silently downgrade if destination lacks required capability
        if cargo_type in ("perishables", "fresh_salmon", "pharmaceuticals") and not dest.get("cold_chain"):
            cargo_type = "general_freight"
        if cargo_type == "dangerous_goods" and not dest.get("dangerous_goods"):
            cargo_type = "general_freight"

    distance_nm          = haversine_nm(
        origin["lat"], origin["lon"], dest["lat"], dest["lon"]
    )
    annual_tonnes        = origin.get("annual_cargo_tonnes")
    weight_kg, volume_m3 = _generate_weight_volume(cargo_type, annual_tonnes)

    # Enforce an aircraft payload cap when one is given
    if max_weight_kg and weight_kg > max_weight_kg:
        density = weight_kg / volume_m3 if volume_m3 else 150
        weight_kg = round(max_weight_kg * random.uniform(0.6, 1.0), 1)
        volume_m3 = round(weight_kg / density, 2)

    demand_index  = origin.get("cargo_demand_index") or 50
    rate_jitter   = random.uniform(0.95, 1.05)
    seasonal_mult = get_seasonal_multiplier(cargo_type, dt, origin.get("region", ""))

    revenue = calculate_revenue(
        weight_kg, distance_nm, cargo_type, demand_index,
        rate_jitter=rate_jitter, seasonal_multiplier=seasonal_mult,
        origin_country=origin.get("country_code"),
        dest_country=dest.get("country_code"),
    )

    expiry_h = EXPIRY_HOURS.get(cargo_type, 48)
    return {
        "job_id":             str(uuid.uuid4()),
        "cargo_type":         cargo_type,
        "weight_kg":          weight_kg,
        "volume_m3":          volume_m3,
        "revenue_usd":        revenue,      # snapshot — recalculate on read for AVAILABLE jobs
        "rate_jitter":        round(rate_jitter, 6),   # frozen per-job market noise
        "demand_index":       int(demand_index),        # origin demand at creation time
        "status":             "AVAILABLE",
        "created_at":         dt.isoformat(),
        "expires_at":         (dt + timedelta(hours=expiry_h)).isoformat(),
        "assigned_flight_id": None,
        "run_id":             run_id,
    }


# ── Graph write helpers ───────────────────────────────────────────────────────

def write_job_to_graph(
    gc: GraphClient,
    job: dict,
    origin_icao: str,
    dest_icao: str,
) -> None:
    """Upsert CargoJob node + ORIGINATES_AT + DESTINED_FOR edges."""
    node = CargoJobNode(**job)
    gc.upsert_node(Labels.CARGO_JOB, {"job_id": node.job_id}, node.to_props())
    R.cargo_originates_at(gc, node.job_id, origin_icao)
    R.cargo_destined_for(gc, node.job_id, dest_icao)


def expire_stale_jobs(gc: GraphClient) -> int:
    """Mark AVAILABLE jobs past their expires_at as EXPIRED."""
    now = datetime.now(timezone.utc).isoformat()
    result = gc.write(
        "MATCH (cj:CargoJob {status:'AVAILABLE'}) "
        "WHERE cj.expires_at < $now "
        "SET cj.status = 'EXPIRED' "
        "RETURN count(cj) AS expired",
        {"now": now},
    )
    count = result[0]["expired"] if result else 0
    if count:
        log.info("Expired %d stale cargo jobs.", count)
    return count


def purge_old_jobs(gc: GraphClient, retain_days: int = 3) -> int:
    """Permanently delete EXPIRED jobs older than retain_days.

    Jobs are deleted by DETACH DELETE so all relationships
    (ORIGINATES_AT, DESTINED_FOR) are removed with them.
    """
    from datetime import timedelta
    cutoff = (datetime.now(timezone.utc) - timedelta(days=retain_days)).isoformat()
    result = gc.write(
        "MATCH (cj:CargoJob {status:'EXPIRED'}) "
        "WHERE cj.expires_at < $cutoff "
        "DETACH DELETE cj "
        "RETURN count(cj) AS purged",
        {"cutoff": cutoff},
    )
    count = result[0]["purged"] if result else 0
    if count:
        log.info("Purged %d expired cargo jobs older than %d days.", count, retain_days)
    return count


def backfill_null_jitter_jobs(gc: GraphClient) -> int:
    """Set default rate_jitter=1.0 and demand_index=50 on AVAILABLE jobs that
    were created before these fields were added to the schema.

    Safe to call on every cycle — WHERE clause ensures only NULL-valued nodes
    are touched, so fully-populated jobs are never overwritten.
    """
    result = gc.write(
        "MATCH (cj:CargoJob {status:'AVAILABLE'}) "
        "WHERE cj.rate_jitter IS NULL OR cj.demand_index IS NULL "
        "SET cj.rate_jitter   = coalesce(cj.rate_jitter,  1.0), "
        "    cj.demand_index  = coalesce(cj.demand_index, 50) "
        "RETURN count(cj) AS patched",
    )
    count = result[0]["patched"] if result else 0
    if count:
        log.info("Backfilled rate_jitter/demand_index on %d legacy AVAILABLE jobs.", count)
    return count


def get_pool_health(gc: GraphClient) -> dict[str, dict]:
    """Available job counts per airport vs minimum thresholds."""
    rows = gc.query(
        "MATCH (ap:Airport)<-[:ORIGINATES_AT]-(cj:CargoJob {status:'AVAILABLE'}) "
        "RETURN ap.icao AS icao, ap.node_role AS role, count(cj) AS open_jobs"
    )
    health: dict[str, dict] = {}
    for row in rows:
        minimum = MINIMUM_POOL_SIZE.get(row["role"], 3)
        health[row["icao"]] = {
            "open_jobs": row["open_jobs"],
            "minimum":   minimum,
            "healthy":   row["open_jobs"] >= minimum,
        }
    return health


# ── Surge event ───────────────────────────────────────────────────────────────

def _generate_surge_job(
    origin: dict,
    dest: dict,
    dt: datetime,
    run_id: Optional[str] = None,
) -> dict:
    """Large unplanned shipment — 2–3× normal weight, premium revenue."""
    surge_type = random.choice(["outsize_heavy", "automotive_parts"])
    w_min, w_max = WEIGHT_RANGES[surge_type]
    weight   = round(random.uniform(w_min * 2, w_max), 1)
    weight   = min(weight, w_max)
    d_min, d_max = DENSITY_KG_M3[surge_type]
    volume   = round(weight / random.uniform(d_min, d_max), 2)

    distance_nm  = haversine_nm(
        origin["lat"], origin["lon"], dest["lat"], dest["lon"]
    )
    demand_index = origin.get("cargo_demand_index") or 50
    surge_jitter = round(random.uniform(2.0, 3.0), 6)   # surge premium frozen at creation
    base_rev = calculate_revenue(
        weight, distance_nm, surge_type, demand_index,
        origin_country=origin.get("country_code"),
        dest_country=dest.get("country_code"),
    )
    revenue  = round(base_rev * surge_jitter, 2)

    expiry_h = EXPIRY_HOURS[surge_type]
    return {
        "job_id":             str(uuid.uuid4()),
        "cargo_type":         surge_type,
        "weight_kg":          weight,
        "volume_m3":          volume,
        "revenue_usd":        revenue,
        "rate_jitter":        surge_jitter,   # frozen surge multiplier (2.0–3.0)
        "demand_index":       int(demand_index),
        "status":             "AVAILABLE",
        "created_at":         dt.isoformat(),
        "expires_at":         (dt + timedelta(hours=expiry_h)).isoformat(),
        "assigned_flight_id": None,
        "run_id":             run_id,
    }


# ── Cycle runner ──────────────────────────────────────────────────────────────

CONTRACT_JOB_EXPIRY_HOURS = 72   # one generation cycle: the contract flies every cycle


def _contract_aircraft(gc: GraphClient, newsky_codes: list[str]) -> list[dict]:
    """One active aircraft of each contract type (performance fields only)."""
    rows = gc.query(
        "MATCH (ac:Aircraft) WHERE ac.status = 'active' AND ac.newsky_code IN $codes "
        "RETURN ac.newsky_code AS newsky_code, ac.airframe_icao AS airframe_icao, "
        "ac.range_nm AS range_nm, ac.fuel_capacity_kg AS fuel_capacity_kg, "
        "ac.max_cargo_weight_kg AS max_cargo_weight_kg, ac.fuel_burn_kg_hr AS fuel_burn_kg_hr, "
        "ac.mtow_kg AS mtow_kg, ac.mlw_kg AS mlw_kg, ac.oew_kg AS oew_kg, ac.mzfw_kg AS mzfw_kg",
        {"codes": newsky_codes},
    )
    by_code: dict[str, dict] = {}
    for r in rows:
        by_code.setdefault(r["newsky_code"], r)
    return list(by_code.values())


def generate_contract_job(
    gc: GraphClient,
    origin: dict,
    dest: dict,
    contract: dict,
    leg: dict,
    dt: datetime,
    run_id: Optional[str] = None,
) -> Optional[dict]:
    """One contract load for a contract leg (data/contracts.json).

    Weight = the smallest payload any contract aircraft type can lift on this
    leg today (altitude/temperature/runway limits included) × the leg's load
    factor.  Revenue is priced by the hour for that aircraft; the flight
    planner re-prices it for whichever aircraft actually flies it.
    """
    from src.tools.payload_range import route_capability
    from src.tools.contracts import contract_flight_revenue

    distance_nm = haversine_nm(origin["lat"], origin["lon"], dest["lat"], dest["lon"])
    options = []
    for ac in _contract_aircraft(gc, contract["aircraft_types"]):
        cap = route_capability(ac, distance_nm, origin, dest, dt)
        if (cap.get("max_payload_kg") or 0) > 0 and cap["status"] != "out_of_range":
            options.append((cap["max_payload_kg"], ac))
    if not options:
        log.warning("Contract %s: no aircraft can fly %s→%s", contract["id"],
                    origin["icao"], dest["icao"])
        return None
    cap_kg, ac = min(options, key=lambda o: o[0])

    lo, hi = leg.get("load_factor", [0.6, 0.9])
    cargo_type = leg["cargo_type"]
    weight_kg = round(cap_kg * random.uniform(lo, hi), 1)
    d_lo, d_hi = DENSITY_KG_M3.get(cargo_type, (150, 250))
    volume_m3 = round(weight_kg / random.uniform(d_lo, d_hi), 2)
    revenue = contract_flight_revenue(contract, distance_nm, ac["fuel_burn_kg_hr"],
                                      ac["airframe_icao"], origin, dest, weight_kg)
    return {
        "job_id":             str(uuid.uuid4()),
        "cargo_type":         cargo_type,
        "weight_kg":          weight_kg,
        "volume_m3":          volume_m3,
        "revenue_usd":        revenue,
        "rate_jitter":        1.0,
        "demand_index":       int(origin.get("cargo_demand_index") or 50),
        "status":             "AVAILABLE",
        "created_at":         dt.isoformat(),
        "expires_at":         (dt + timedelta(hours=CONTRACT_JOB_EXPIRY_HOURS)).isoformat(),
        "assigned_flight_id": None,
        "run_id":             run_id,
        "contract_id":        contract["id"],
        "description":        leg.get("description"),
    }


def _open_contract_job_exists(gc: GraphClient, contract_id: str, o: str, d: str) -> bool:
    rows = gc.query(
        "MATCH (cj:CargoJob {status:'AVAILABLE', contract_id:$c})-[:ORIGINATES_AT]->(:Airport {icao:$o}) "
        "MATCH (cj)-[:DESTINED_FOR]->(:Airport {icao:$d}) RETURN count(cj) AS n",
        {"c": contract_id, "o": o, "d": d},
    )
    return bool(rows and rows[0]["n"])


def run_cycle(
    gc: GraphClient,
    dt: Optional[datetime] = None,
    run_id: Optional[str] = None,
    agent: str = "script",
    reasoning: Optional[str] = None,
    model: Optional[str] = None,
) -> dict:
    """
    Run one full 3-day cargo generation cycle.

    1. Expire stale jobs (mark AVAILABLE → EXPIRED past expires_at).
    2. Purge old EXPIRED nodes (retain 7 days for audit, then DETACH DELETE).
    3. Query every airport with a scheduled route (CONNECTS edges).
    4. For each scheduled route: generate jobs, plus an optional surge.
    5. Write all jobs + edges to Neo4j.
    6. Write a DecisionLog node.
    7. Return pool health summary including run_id.
    """
    if dt is None:
        dt = datetime.now(timezone.utc)
    if run_id is None:
        run_id = str(uuid.uuid4())

    t_start = datetime.now(timezone.utc)
    log.info("Cargo cycle starting — %s  run_id=%s  agent=%s", dt.isoformat(), run_id, agent)

    expired       = expire_stale_jobs(gc)
    purge_old_jobs(gc, retain_days=7)       # physically delete EXPIRED nodes older than 7 days
    backfill_null_jitter_jobs(gc)           # patch legacy jobs that predate rate_jitter field
    airports      = get_route_origins(gc)
    jobs_created  = 0
    surges        = 0

    for origin in airports:
        icao      = origin["icao"]
        node_role = origin.get("node_role", "focus_city")

        # ── Per scheduled route — guaranteed job slots ───────────────────────
        destinations = get_route_destinations(gc, origin)
        if not destinations:
            log.debug("No scheduled routes from %s — skipping.", icao)
            continue

        # Guarantee a minimum of 2 jobs per O-D pair so every available route
        # has enough consolidated freight to approach widebody break-even.
        # Additional jobs (up to calculate_job_count total per dest) add volume
        # on busy/hub airports without flooding smaller focus cities.
        # Contract legs (data/contracts.json) get one contract load per cycle
        # instead of per-kg jobs: the customer has bought the aircraft's time.
        from src.tools.contracts import contract_leg
        per_kg_dests = []
        for dest in destinations:
            hit = contract_leg(icao, dest["icao"])
            if not hit:
                per_kg_dests.append(dest)
                continue
            contract, leg = hit
            if _open_contract_job_exists(gc, contract["id"], icao, dest["icao"]):
                continue
            job = generate_contract_job(gc, origin, dest, contract, leg, dt, run_id=run_id)
            if job:
                write_job_to_graph(gc, job, icao, dest["icao"])
                jobs_created += 1
        destinations = per_kg_dests
        if not destinations:
            continue

        base_per_od = 2
        bonus_count = max(0, calculate_job_count(origin, dt) - base_per_od * len(destinations))
        for dest in destinations:
            for _ in range(base_per_od):
                job = generate_single_job(origin, dest, dt, run_id=run_id)
                if job:
                    write_job_to_graph(gc, job, icao, dest["icao"])
                    jobs_created += 1

        # Distribute any bonus jobs randomly across destinations (hub uplift)
        for _ in range(max(0, bonus_count)):
            dest = random.choice(destinations)
            job  = generate_single_job(origin, dest, dt, run_id=run_id)
            if job:
                write_job_to_graph(gc, job, icao, dest["icao"])
                jobs_created += 1

        # Surge event
        if random.random() < SURGE_PROB.get(node_role, 0.0):
            dest      = random.choice(destinations)
            surge_job = _generate_surge_job(origin, dest, dt, run_id=run_id)
            write_job_to_graph(gc, surge_job, icao, dest["icao"])
            surges += 1
            log.info(
                "SURGE  %s  %.0f kg  %s → %s  $%.0f",
                surge_job["cargo_type"], surge_job["weight_kg"],
                icao, dest["icao"], surge_job["revenue_usd"],
            )

    health    = get_pool_health(gc)
    unhealthy = [k for k, v in health.items() if not v["healthy"]]
    cycle_ms  = int((datetime.now(timezone.utc) - t_start).total_seconds() * 1000)

    # Write DecisionLog node (with region summary snapshot)
    import json as _json
    from collections import defaultdict as _dd
    from src.knowledge_graph.schema import DecisionLogNode
    reg_snap: dict = _dd(lambda: {"jobs": 0, "types": _dd(int)})
    for icao, h in health.items():
        pass   # health doesn't have region — query separately
    jobs_by_region = gc.query(
        "MATCH (cj:CargoJob {run_id:$rid})-[:ORIGINATES_AT]->(o:Airport) "
        "RETURN o.region AS region, cj.cargo_type AS cargo_type, count(*) AS n",
        {"rid": run_id},
    )
    for row in jobs_by_region:
        reg = row["region"] or "Unknown"
        reg_snap[reg]["jobs"]              += row["n"]
        reg_snap[reg]["types"][row["cargo_type"]] += row["n"]
    region_summary = _json.dumps({
        r: {"jobs": v["jobs"], "types": dict(v["types"])}
        for r, v in reg_snap.items()
    })

    log_node = DecisionLogNode(
        run_id=run_id,
        timestamp=dt.isoformat(),
        agent=agent,
        action="RUN_CYCLE",
        jobs_created=jobs_created,
        surges=surges,
        expired=expired,
        model=model,
        reasoning=reasoning,
        cycle_ms=cycle_ms,
        region_summary=region_summary,
    )
    gc.upsert_node(Labels.DECISION_LOG, {"run_id": run_id}, log_node.to_props())

    summary = {
        "run_id":             run_id,
        "cycle_at":           dt.isoformat(),
        "agent":              agent,
        "jobs_created":       jobs_created,
        "surges":             surges,
        "expired":            expired,
        "cycle_ms":           cycle_ms,
        "pool_health":        health,
        "unhealthy_airports": unhealthy,
    }
    log.info(
        "Cycle done — run_id=%s  %d jobs, %d surges, %d expired, %d unhealthy  (%dms)",
        run_id, jobs_created, surges, expired, len(unhealthy), cycle_ms,
    )
    return summary
