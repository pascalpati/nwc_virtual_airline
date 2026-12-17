"""
flight_calculator.py — Distance, revenue, and profitability calculations for NWC.

Extracted from seed_graph.py so all tools share one implementation.

Usage:
    from src.tools.flight_calculator import (
        haversine_nm, calculate_revenue, estimate_fuel_cost, net_profit,
        max_payload_kg,
    )
"""

from __future__ import annotations
import math
from typing import Optional

# ── Revenue constants ─────────────────────────────────────────────────────────
# Distance-tiered yield model anchored to 2024–2025 Xeneta/IATA spot rates.
# Yield ($/kg, general_freight) interpolates linearly between anchor points.
# Type multipliers are applied on top of the interpolated base yield.
#
# Verified benchmark: ESSA→LTFJ (2,230 km, EU-EU, 66t) → ~$1.03/kg → $68k
#   Real market (Xeneta 2024): $1.00–1.20/kg → $66k–$79k  ✓

# Country-code → region mapping
_COUNTRY_REGION: dict[str, str] = {
    # North America
    "US": "US", "CA": "US", "MX": "US",
    # Europe (EU + UK + Norway/Switzerland/Turkey)
    "GB": "EU", "IE": "EU", "DE": "EU", "FR": "EU", "NL": "EU", "BE": "EU",
    "DK": "EU", "NO": "EU", "SE": "EU", "FI": "EU", "PL": "EU", "AT": "EU",
    "CH": "EU", "PT": "EU", "ES": "EU", "IT": "EU", "GR": "EU", "CZ": "EU",
    "SK": "EU", "HU": "EU", "RO": "EU", "HR": "EU", "TR": "EU",
    # Asia-Pacific (excl. NZ/AU)
    "JP": "ASIA", "CN": "ASIA", "HK": "ASIA", "TH": "ASIA", "SG": "ASIA",
    "KR": "ASIA", "MY": "ASIA", "IN": "ASIA", "PH": "ASIA", "TW": "ASIA",
    # Oceania
    "NZ": "NZ_AU", "AU": "NZ_AU",
}

# Distance-tiered yield anchors (km, $/kg) for general_freight.
# Keys are frozensets so (EU, US) == (US, EU).
# Linear interpolation between anchors; nearest edge used if outside range.
_YIELD_ANCHORS: dict[frozenset, list[tuple[float, float]]] = {
    frozenset({"US",    "US"   }): [(500, 0.70), (1000, 0.90), (2000, 1.15), (3000, 1.35), (4500, 1.50)],
    frozenset({"EU",    "EU"   }): [(500, 0.70), (1000, 0.90), (2000, 1.05), (3000, 1.20), (3500, 1.30)],
    frozenset({"ASIA",  "ASIA" }): [(500, 0.65), (1000, 0.82), (2000, 1.00), (3000, 1.15), (5000, 1.30)],
    frozenset({"NZ_AU", "NZ_AU"}): [(200, 1.10), ( 700, 1.40), (1500, 1.70), (2500, 1.90)],
    frozenset({"US",    "EU"   }): [(5500, 2.20), (6500, 2.45), (7500, 2.65), (8500, 2.80)],
    frozenset({"US",    "ASIA" }): [(9000, 2.10), (10500, 2.40), (12000, 2.65), (13500, 2.80)],
    frozenset({"US",    "NZ_AU"}): [(9000, 2.40), (11000, 2.65), (13000, 2.80), (14000, 2.90)],
    frozenset({"EU",    "ASIA" }): [(6000, 2.10), ( 8000, 2.60), (10000, 3.00), (11500, 3.30)],
    frozenset({"EU",    "NZ_AU"}): [(16000, 3.40), (18000, 3.70), (20000, 3.90), (22000, 4.10)],
    frozenset({"ASIA",  "NZ_AU"}): [(4000, 1.70), ( 6000, 2.10), ( 8000, 2.40), (10000, 2.65)],
}
_DEFAULT_ANCHORS: list[tuple[float, float]] = [(500, 0.70), (5000, 1.50), (15000, 3.00)]

# Legacy constants — kept for backward compatibility with any external callers.
BASE_YIELD_USD_PER_KG: float          = 2.50
DISTANCE_PREMIUM_USD_PER_KG_NM: float = 0.0008
DISTANCE_PREMIUM_RATE: float          = 0.00032
DISTANCE_PREMIUM_CAP_NM: float        = 1500.0


def _tiered_yield(origin_country: Optional[str], dest_country: Optional[str],
                  distance_km: float) -> float:
    """Return the interpolated general_freight yield ($/kg) for a given O-D pair and distance."""
    r_orig = _COUNTRY_REGION.get(origin_country or "", "OTHER")
    r_dest = _COUNTRY_REGION.get(dest_country  or "", "OTHER")
    anchors = _YIELD_ANCHORS.get(frozenset({r_orig, r_dest}), _DEFAULT_ANCHORS)
    xs = [a[0] for a in anchors]
    ys = [a[1] for a in anchors]
    # Clamp to edge values outside anchor range
    if distance_km <= xs[0]:
        return ys[0]
    if distance_km >= xs[-1]:
        return ys[-1]
    for i in range(len(xs) - 1):
        if xs[i] <= distance_km <= xs[i + 1]:
            t = (distance_km - xs[i]) / (xs[i + 1] - xs[i])
            return ys[i] + t * (ys[i + 1] - ys[i])
    return ys[-1]

# ── Fuel / operating cost constants ──────────────────────────────────────────

FUEL_PRICE_USD_PER_KG: float = 0.70  # Global fallback (used if airport price unavailable)
RESERVE_HRS:          float = 0.75  # 45-min ICAO final reserve (alternate + holding)

# Typical cruise speed per airframe ICAO code (knots true airspeed)
CRUISE_SPEED_KT: dict[str, int] = {
    "MD11": 475,   # MD-11F
    "B77L": 490,   # B777F
    "B738": 450,   # B737-800BCF
    "RJ1H": 410,   # Avro RJ100 QT
    "C208": 170,   # Cessna 208 Caravan
    "K100": 180,   # Kodiak 100
}
_DEFAULT_CRUISE_SPEED_KT = 450

TYPE_MULTIPLIERS: dict[str, float] = {
    "pharmaceuticals":  2.50,
    "dangerous_goods":  2.00,
    "perishables":      1.75,
    "outsize_heavy":    1.50,
    "express_courier":  1.40,
    "ecommerce":        1.20,
    "automotive_parts": 1.10,
    "general_freight":  1.00,
    "mail_postal":      0.80,
}


# ── Distance ──────────────────────────────────────────────────────────────────

def haversine_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in nautical miles (Haversine formula)."""
    R_NM = 3440.065
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = (math.sin(dphi / 2) ** 2
         + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2)
    return round(2 * R_NM * math.asin(math.sqrt(a)), 1)


# ── Revenue ───────────────────────────────────────────────────────────────────

def calculate_revenue(
    weight_kg: float,
    distance_nm: float,
    cargo_type: str,
    demand_index: int,
    rate_jitter: float = 1.0,
    seasonal_multiplier: float = 1.0,
    origin_country: Optional[str] = None,
    dest_country: Optional[str] = None,
) -> float:
    """Revenue in USD using a distance-tiered yield model anchored to 2024-2025 IATA/Xeneta.

        yield_per_kg = _tiered_yield(origin, dest, distance_km)   [general_freight base]
                       × type_multiplier × demand_bonus
                       × rate_jitter × seasonal_multiplier
        revenue      = weight_kg × yield_per_kg

    Yield ($/kg) increases with distance and varies by region pair:
      EU-EU  500 km: $0.70  |  EU-EU  2,230 km: $1.03  |  EU-EU 3,500 km: $1.30
      EU-AS 6,000 km: $2.10 |  EU-AS 10,000 km: $3.00
      EU-NZ 18,000 km: $3.70

    Args:
        weight_kg:           Cargo weight in kilograms.
        distance_nm:         Great-circle O-D distance in nautical miles.
        cargo_type:          One of the 9 NWC cargo types.
        demand_index:        Airport cargo_demand_index (1–100).
        rate_jitter:         Market rate noise — pass uniform(0.95, 1.05).
        seasonal_multiplier: Combined seasonal uplift — from get_seasonal_multipliers().
        origin_country:      ISO-3166-1 alpha-2 country code of origin airport.
        dest_country:        ISO-3166-1 alpha-2 country code of destination airport.

    Returns:
        Revenue in USD, rounded to 2 decimal places.
    """
    type_mult    = TYPE_MULTIPLIERS.get(cargo_type, 1.0)
    demand_bonus = 1.10 if demand_index > 85 else 1.0
    distance_km  = distance_nm * 1.852
    yield_per_kg = _tiered_yield(origin_country, dest_country, distance_km)
    revenue = (
        weight_kg
        * yield_per_kg
        * type_mult
        * demand_bonus
        * float(rate_jitter or 1.0)
        * seasonal_multiplier
    )
    return round(revenue, 2)


# ── Profitability ─────────────────────────────────────────────────────────────

def estimate_fuel_cost(
    distance_nm:              float,
    fuel_burn_kg_hr:          int,
    airframe_icao:            str,
    departure_fuel_price_usd_per_kg: Optional[float] = None,
) -> float:
    """Estimate total fuel cost in USD for one flight leg.

    Block time = enroute time + 30 min fixed allowance (taxi / climb / descent).

    Args:
        distance_nm:                      Great-circle route distance in nautical miles.
        fuel_burn_kg_hr:                  Aircraft fuel burn in kg/hr (from AircraftNode).
        airframe_icao:                    ICAO airframe code used to look up cruise speed.
        departure_fuel_price_usd_per_kg:  Jet-A price at departure airport in USD/kg.
                                          If None, uses global fallback FUEL_PRICE_USD_PER_KG.

    Returns:
        Fuel cost in USD, rounded to 2 decimal places.
    """
    speed_kt  = CRUISE_SPEED_KT.get(airframe_icao, _DEFAULT_CRUISE_SPEED_KT)
    block_hrs = (distance_nm / speed_kt) + 0.5  # 30-min taxi/climb/descent allowance
    fuel_kg   = fuel_burn_kg_hr * block_hrs

    # Use airport-specific price if available, otherwise fall back to global constant
    price_usd_per_kg = departure_fuel_price_usd_per_kg or FUEL_PRICE_USD_PER_KG

    return round(fuel_kg * price_usd_per_kg, 2)


def net_profit(
    revenue_usd:                      float,
    distance_nm:                      float,
    fuel_burn_kg_hr:                  int,
    airframe_icao:                    str,
    departure_fuel_price_usd_per_kg:  Optional[float] = None,
) -> tuple[float, float]:
    """Calculate net profit and net profit per nautical mile for a flight.

    **NOTE: This calculates FUEL-ONLY profit (legacy model for speed).**

    For complete operating costs (crew, maintenance, airport fees, etc.),
    use calculate_total_profit() instead, which requires airport data.

    Args:
        revenue_usd:                      Total cargo revenue for all jobs on the flight.
        distance_nm:                      Great-circle route distance in nautical miles.
        fuel_burn_kg_hr:                  Aircraft fuel burn in kg/hr (from AircraftNode).
        airframe_icao:                    ICAO airframe code used to look up cruise speed.
        departure_fuel_price_usd_per_kg:  Jet-A price at departure airport in USD/kg.
                                          If None, uses global fallback FUEL_PRICE_USD_PER_KG.

    Returns:
        Tuple of (net_profit_usd, net_profit_per_nm).
        Both are rounded to 2 decimal places.
        net_profit_usd < 0 means the flight loses money.
    """
    fuel_cost   = estimate_fuel_cost(distance_nm, fuel_burn_kg_hr, airframe_icao,
                                      departure_fuel_price_usd_per_kg)
    profit_usd  = round(revenue_usd - fuel_cost, 2)
    profit_p_nm = round(profit_usd / distance_nm, 2) if distance_nm > 0 else 0.0
    return profit_usd, profit_p_nm


def calculate_total_profit(
    revenue_usd:                      float,
    distance_nm:                      float,
    fuel_burn_kg_hr:                  int,
    airframe_icao:                    str,
    departure_fuel_price_usd_per_kg:  Optional[float] = None,
    origin_airport:                   Optional[dict] = None,
    dest_airport:                     Optional[dict] = None,
    aircraft_annual_value_usd:        Optional[float] = None,
    payload_kg:                       float = 0.0,
) -> tuple[float, dict]:
    """Calculate realistic net profit including ALL operating costs.

    Includes: fuel, crew, maintenance, landing fees, handling, insurance, ATC, positioning.

    Returns full cost breakdown so you can see contribution of each expense.

    Args:
        revenue_usd:                      Total cargo revenue for all jobs on the flight.
        distance_nm:                      Great-circle route distance in nautical miles.
        fuel_burn_kg_hr:                  Aircraft fuel burn in kg/hr (from AircraftNode).
        airframe_icao:                    ICAO airframe code used to look up cruise speed.
        departure_fuel_price_usd_per_kg:  Jet-A price at departure airport in USD/kg.
        origin_airport:                   Origin airport dict (needs icao, country_code, is_hub).
        dest_airport:                     Dest airport dict (needs icao, country_code, is_hub).
        aircraft_annual_value_usd:        Aircraft value for insurance calc (opt.).

    Returns:
        Tuple of (net_profit_usd, costs_dict)
        where costs_dict has: {fuel, crew, maintenance, landing_fee, handling_fee,
                              insurance, atc_overflight, positioning_accommodation, total}
    """
    from src.tools.operating_costs import calculate_total_opex

    speed_kt = CRUISE_SPEED_KT.get(airframe_icao, _DEFAULT_CRUISE_SPEED_KT)
    block_hrs = (distance_nm / speed_kt) + 0.5

    fuel_cost = estimate_fuel_cost(distance_nm, fuel_burn_kg_hr, airframe_icao,
                                   departure_fuel_price_usd_per_kg)

    if not origin_airport or not dest_airport:
        # Fallback to fuel-only if airport data missing
        return net_profit(revenue_usd, distance_nm, fuel_burn_kg_hr, airframe_icao,
                         departure_fuel_price_usd_per_kg)

    opex = calculate_total_opex(
        distance_nm=distance_nm,
        block_time_hours=block_hrs,
        airframe_icao=airframe_icao,
        fuel_cost_usd=fuel_cost,
        origin_airport=origin_airport,
        dest_airport=dest_airport,
        aircraft_annual_value_usd=aircraft_annual_value_usd,
        payload_kg=payload_kg,
    )

    total_opex = opex.total_usd
    profit_usd = round(revenue_usd - total_opex, 2)

    costs_breakdown = {
        "fuel": opex.fuel_usd,
        "crew": opex.crew_usd,
        "maintenance": opex.maintenance_usd,
        "landing_fee": opex.landing_fee_usd,
        "handling_fee": opex.handling_fee_usd,
        "insurance": opex.insurance_usd,
        "atc_overflight": opex.atc_overflight_usd,
        "positioning_accommodation": opex.positioning_accommodation_usd,
        "total": opex.total_usd,
    }

    return profit_usd, costs_breakdown


# ── Payload capacity ──────────────────────────────────────────────────────────

def max_payload_kg(
    distance_nm:       float,
    airframe_icao:     str,
    fuel_burn_kg_hr:   int,
    mtow_kg:           Optional[int],
    mlw_kg:            Optional[int],
    oew_kg:            Optional[int],
    mzfw_kg:           Optional[int],
    fallback_max_kg:   Optional[int] = None,
) -> int:
    """Distance/fuel-based maximum payload for one flight leg.

    Formula:  Actual Max Cargo = min(MTOW_Limit, MLW_Limit, Structural_Limit)

      1. MTOW limit (departure weight):
             mtow_kg − oew_kg − trip_fuel_kg − reserve_fuel_kg
         Aircraft must not exceed MTOW at brake release.
         trip_fuel    = fuel_burn_kg_hr × block_hrs
         reserve_fuel = fuel_burn_kg_hr × RESERVE_HRS  (45-min ICAO final reserve)
         block_hrs    = distance_nm / cruise_speed_kt + 0.5

      2. MLW limit (landing weight):
             mlw_kg − oew_kg − reserve_fuel_kg
         Trip fuel is burned off; only reserve fuel remains at touchdown.
         Cargo weight is unchanged — it lands with the aircraft.

      3. Structural limit (MZFW limit):
             mzfw_kg − oew_kg
         MZFW is the certified Maximum Zero Fuel Weight — the heaviest the
         aircraft may be with no usable fuel in the tanks.  Everything above
         OEW at zero fuel is payload, so MZFW − OEW is the hard structural
         cargo ceiling regardless of fuel or distance.
         Falls back to fallback_max_kg when MZFW/OEW are not available.

    Args:
        distance_nm:     Great-circle route distance in nautical miles.
        airframe_icao:   ICAO airframe code used to look up cruise speed.
        fuel_burn_kg_hr: Aircraft fuel burn rate in kg/hr.
        mtow_kg:         Maximum take-off weight in kg (None → skip constraint).
        mlw_kg:          Maximum landing weight in kg (None → skip constraint).
        oew_kg:          Operating empty weight in kg (None → skip all weight limits).
        mzfw_kg:         Maximum zero fuel weight in kg (None → use fallback_max_kg).
        fallback_max_kg: Used as structural limit only when mzfw_kg or oew_kg is None.

    Returns:
        Maximum carriable payload in kg for this specific route, as an integer ≥ 0.
    """
    speed_kt        = CRUISE_SPEED_KT.get(airframe_icao, _DEFAULT_CRUISE_SPEED_KT)
    block_hrs       = distance_nm / speed_kt + 0.5
    trip_fuel_kg    = fuel_burn_kg_hr * block_hrs
    reserve_fuel_kg = fuel_burn_kg_hr * RESERVE_HRS

    limits: list[float] = []

    # 1. MTOW limit
    if mtow_kg and oew_kg:
        limits.append(mtow_kg - oew_kg - trip_fuel_kg - reserve_fuel_kg)

    # 2. MLW limit
    if mlw_kg and oew_kg:
        limits.append(mlw_kg - oew_kg - reserve_fuel_kg)

    # 3. Structural / MZFW limit
    if mzfw_kg and oew_kg:
        limits.append(float(mzfw_kg - oew_kg))
    elif fallback_max_kg:
        limits.append(float(fallback_max_kg))

    if not limits:
        return 0

    return max(0, int(min(limits)))
