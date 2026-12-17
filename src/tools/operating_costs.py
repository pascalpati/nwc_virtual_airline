"""
operating_costs.py — Comprehensive operating cost calculator for NWC flights.

Calculates all direct and indirect operating costs per flight leg:
  - Fuel (airport-specific, per kg)
  - Crew (based on block time and rates)
  - Maintenance (per flight hour, aircraft-specific)
  - Airport fees (landing + handling, airport-specific)
  - Insurance (per flight hour, aircraft-specific)
  - ATC/Overflight (distance-based)
  - Allocation overhead (crew accommodation, positioning)

Usage:
    from src.tools.operating_costs import calculate_total_opex
    
    opex = calculate_total_opex(
        distance_nm=500,
        airframe_icao='B77L',
        origin_airport={'country_code': 'GB', ...},
        dest_airport={'country_code': 'DE', ...},
    )
    # Returns: {fuel: 15000, crew: 2500, maintenance: 8000, ...}
"""

from typing import Optional
from dataclasses import dataclass

# ── Operating Cost Rate Cards ────────────────────────────────────────────────

# CREW COSTS (all-in hourly rate: base salary + benefits 35% + per diem + training allocation)
# Applied against EFFECTIVE duty hours, not raw block time (see CREW_MIN_DUTY_HOURS below).
# Turboprops (C208, K100) are single-pilot.
CREW_COSTS_USD_PER_HOUR = {
    "B77L": 950,   # B777F — 2 pilots, widebody seniority
    "MD11": 850,   # MD-11F — 2 pilots, experienced crews command premium
    "B738": 550,   # B737-800BCF — 2 pilots, narrowbody international
    "RJ1H": 420,   # Avro RJ100 QT — 2 pilots, regional/short-haul
    "C208": 180,   # Cessna 208 — single pilot, light turboprop
    "K100": 200,   # Kodiak 100 — single pilot, STOL/bush ops premium
    "A306": 490,   # Airbus A300 (retired)
    "A333": 510,   # Airbus A330 (retired)
}

# MINIMUM DUTY HOURS per flight (crew pay guarantee floor).
# Pilots report 2 hrs before departure and are released ~1 hr after landing.
# Union contracts (ALPA) enforce a minimum pay guarantee even on short legs,
# so effective paid hours = max(block_time + PRE_POST_DUTY_HRS, minimum).
# PRE_POST_DUTY_HRS = 3.0 (2 hrs pre-flight brief/walk-around + 1 hr post-flight debrief).
# Augmented crew (3rd relief pilot) kicks in above AUGMENTED_CREW_THRESHOLD_HRS.
CREW_PRE_POST_DUTY_HRS  = 3.0   # added to every flight regardless of length
CREW_MIN_DUTY_HRS = {
    "B77L": 5.5,   # widebody international minimum guarantee
    "MD11": 5.5,
    "A306": 5.5,
    "A333": 5.5,
    "B738": 4.5,   # narrowbody international
    "RJ1H": 4.0,   # regional
    "C208": 2.5,   # single-pilot turboprop — lower minimum
    "K100": 2.5,
}
CREW_AUGMENTED_THRESHOLD_HRS = 8.0   # block hours above which a 3rd relief pilot is required
CREW_AUGMENTED_MULTIPLIER    = 1.5   # 3 pilots instead of 2 → +50% crew cost

# MAINTENANCE RESERVES (per flight hour — includes overhaul, parts, labor)
# Rates calibrated to 2025 MRO industry data (Boeing/Airbus economic reports,
# CAPA fleet analysis).  Previous values were 3-6× too high.
# B77L: GE90-115B overhaul ~$2,000/hr + airframe $1,500/hr = $3,500/hr
# MD11: PW4460 overhaul ~$2,500/hr + older airframe $1,500/hr = $4,000/hr
# B738: CFM56 overhaul ~$800/hr + airframe $700/hr = $1,500/hr
# RJ1H: 4× ALF507 overhaul ~$600/hr + airframe $400/hr = $1,000/hr
# C208: PT6A-114 simple, parts cheap = $300/hr
# K100: PT6A-34 same family as C208 = $400/hr
MAINTENANCE_USD_PER_HOUR = {
    "B77L": 3500,   # B777F — GE90 overhaul + airframe
    "MD11": 4000,   # MD-11F — older platform, PW4460 reserves
    "B738": 1500,   # B737-800BCF — mature CFM56, lower cost
    "RJ1H": 1000,   # Avro RJ100 — 4× ALF507, regional reserves
    "C208": 300,    # Cessna 208 — PT6A-114, simple/reliable
    "K100": 400,    # Kodiak 100 — PT6A-34, light reserves
    "A306": 3200,   # Airbus A300 — CF6 overhaul + airframe
    "A333": 3800,   # Airbus A330 — Trent/PW4000 overhaul + airframe
}

# INSURANCE — fixed all-in cost per flight leg (USD).
# Covers all four components of real cargo airline insurance:
#   1. Hull (physical loss/damage — at agreed value, not market value)
#   2. Aviation liability (third-party, crew, ground damage — $500M-1B coverage)
#   3. War risk (mandatory for international operations)
#   4. Cargo liability (loss/damage to shipments carried)
# Source: Atlas Air ~$30M/yr over 80 aircraft (~$375K/aircraft/yr ÷ 365 legs ≈ $1,000/leg).
# Scaled by aircraft size and international exposure.
INSURANCE_USD_PER_FLIGHT = {
    "B77L": 2000,  # B777F — high hull value + $1B liability + international war risk
    "MD11": 1000,  # MD-11F — lower hull value but full international liability
    "B738": 700,   # B737-800BCF — narrowbody, regional/international mix
    "RJ1H": 350,   # Avro RJ100 — smaller hull, regional routes
    "C208": 150,   # Cessna 208 — light aircraft, domestic NZ only
    "K100": 120,   # Kodiak 100 — light aircraft, short NZ postal strips
    "A306": 800,   # A300 (retired)
    "A333": 900,   # A330 (retired)
}

# AIRCRAFT LEASE OVERHEAD — per-flight allocation of daily operating lease cost.
# Formula: monthly_lease / 30.4 days / typical_legs_per_day.
# Replaces the previous flat $750 which missed the dominant fixed cost of widebody ops.
#   B777F: $1.1M/mo ÷ 30.4 ÷ 1.5 legs ≈ $24,000  → rounded to $22,000
#   MD-11F: $130K/mo ÷ 30.4 ÷ 1.5 legs ≈ $2,850   → rounded to $3,000
#   B737-800BCF: $380K/mo ÷ 30.4 ÷ 2.5 legs ≈ $5,000
#   RJ100: $95K/mo ÷ 30.4 ÷ 3 legs ≈ $1,040       → rounded to $1,000
#   C208: $22K/mo ÷ 30.4 ÷ 4 legs ≈ $181           → rounded to $175
#   K100: $15K/mo ÷ 30.4 ÷ 4 legs ≈ $123           → rounded to $125
LEASE_OVERHEAD_USD_PER_FLIGHT = {
    "B77L": 22000,  # B777F
    "MD11":  3000,  # MD-11F
    "B738":  5000,  # B737-800BCF/BDSF
    "RJ1H":  1000,  # Avro RJ100 QT
    "C208":   175,  # Cessna 208 Caravan
    "K100":   125,  # Quest Kodiak 100
    "A306":  2000,  # A300 (retired)
    "A333":  8000,  # A330 (retired)
}

# MTOW lookup for ATC Eurocontrol formula (tonnes)
# Service Units = (distance_km / 100) × sqrt(MTOW_t / 50)
# Charge (EUR) = SU × 77.08  →  USD = SU × 83  (≈ EUR→USD 1.078, 2025)
# For non-Eurocontrol regions flat per-km fallback is used.
MTOW_TONNES: dict[str, float] = {
    "B77L": 348.0,  # B777F
    "MD11": 284.0,  # MD-11F
    "B738": 79.0,   # B737-800BCF
    "RJ1H": 48.0,   # Avro RJ100
    "C208": 3.6,    # Cessna 208
    "K100": 2.7,    # Kodiak 100
    "A306": 170.0,  # A300-600F
    "A333": 230.0,  # A330-200F
}

# Eurocontrol member states (ECAC) — applies weight-based formula
EUROCONTROL_COUNTRY_CODES = {
    "AL", "AM", "AT", "AZ", "BA", "BE", "BG", "BY", "CH", "CY", "CZ",
    "DE", "DK", "EE", "ES", "FI", "FR", "GE", "GR", "HR", "HU", "IE",
    "IS", "IT", "LI", "LT", "LU", "LV", "MD", "ME", "MK", "MT", "NL",
    "NO", "PL", "PT", "RO", "RS", "SE", "SI", "SK", "SM", "TR", "UA",
    "GB", "UK",
}

# Flat per-km fallback for non-Eurocontrol regions (USD/km)
ATC_FLAT_USD_PER_KM: dict[str, float] = {
    "US": 0.0,    # FAA ARTCC — no en-route charge for domestic
    "CA": 0.05,   # Nav Canada
    "AU": 0.12,   # Airservices Australia
    "NZ": 0.10,   # Airways NZ
    "JP": 0.18,   # JCAB
    "HK": 0.12,   # HKCAD
    "CN": 0.15,   # CAAC
    "TH": 0.12,   # AEROTHAI
    "SG": 0.14,   # CAAS
}


@dataclass
class OperatingCosts:
    """Breakdown of all costs for a single flight leg."""
    fuel_usd: float
    crew_usd: float
    maintenance_usd: float
    landing_fee_usd: float
    handling_fee_usd: float
    insurance_usd: float
    atc_overflight_usd: float
    positioning_accommodation_usd: float
    
    @property
    def total_usd(self) -> float:
        """Sum of all operating costs."""
        return sum([
            self.fuel_usd, self.crew_usd, self.maintenance_usd,
            self.landing_fee_usd, self.handling_fee_usd, self.insurance_usd,
            self.atc_overflight_usd, self.positioning_accommodation_usd,
        ])


def calculate_total_opex(
    distance_nm: float,
    block_time_hours: float,
    airframe_icao: str,
    fuel_cost_usd: float,
    origin_airport: dict,
    dest_airport: dict,
    aircraft_annual_value_usd: Optional[float] = None,
    mtow_tonnes: Optional[float] = None,
    payload_kg: float = 0.0,
) -> OperatingCosts:
    """
    Calculate comprehensive operating costs for one flight leg.
    
    Args:
        distance_nm:              Route distance in nautical miles
        block_time_hours:         Total block time (taxi + enroute + descent)
        airframe_icao:            Aircraft type (B77L, MD11, etc.)
        fuel_cost_usd:            Pre-calculated fuel cost
        origin_airport:           Airport dict with icao, country_code, etc.
        dest_airport:             Airport dict with icao, country_code, etc.
        aircraft_annual_value_usd: Aircraft value for insurance calc (opt.)
        mtow_tonnes:              Override MTOW for ATC calc (opt.)
        
    Returns:
        OperatingCosts dataclass with all cost components
    """
    
    # 1. FUEL (pre-calculated by estimate_fuel_cost)
    fuel = fuel_cost_usd
    
    # 2. CREW
    # Effective paid hours = max(block_time + pre/post duty, contract minimum guarantee).
    # Pre/post duty: 2 hrs pre-flight brief/walk-around + 1 hr post-flight debrief = 3 hrs.
    # Long-haul legs (>8 hrs block) require an augmented 3rd relief pilot (+50% cost).
    crew_rate = CREW_COSTS_USD_PER_HOUR.get(airframe_icao, 400)
    min_duty  = CREW_MIN_DUTY_HRS.get(airframe_icao, 4.5)
    effective_crew_hrs = max(block_time_hours + CREW_PRE_POST_DUTY_HRS, min_duty)
    if block_time_hours > CREW_AUGMENTED_THRESHOLD_HRS:
        effective_crew_hrs *= CREW_AUGMENTED_MULTIPLIER
    crew = crew_rate * effective_crew_hrs
    
    # 3. MAINTENANCE (hourly reserve × block time)
    maint_rate = MAINTENANCE_USD_PER_HOUR.get(airframe_icao, 5000)
    maintenance = maint_rate * block_time_hours
    
    # 4. LANDING FEES (size-based, simplified)
    landing_fee = _calculate_landing_fee(origin_airport, airframe_icao)
    
    # 5. GROUND HANDLING (per-kg, airport-specific SGHA rates)
    handling_fee = _calculate_handling_fee(origin_airport, dest_airport, airframe_icao, payload_kg)
    
    # 6. INSURANCE (fixed all-in per-flight cost: hull + liability + war risk + cargo)
    insurance = INSURANCE_USD_PER_FLIGHT.get(airframe_icao, 500)

    # 7. ATC/OVERFLIGHT (Eurocontrol weight-based or flat regional rate)
    effective_mtow = mtow_tonnes if mtow_tonnes is not None else MTOW_TONNES.get(airframe_icao, 50.0)
    atc = _calculate_atc_charges(distance_nm, origin_airport, dest_airport, effective_mtow)

    # 8. LEASE OVERHEAD (per-flight allocation of operating lease cost, aircraft-type specific)
    positioning = LEASE_OVERHEAD_USD_PER_FLIGHT.get(airframe_icao, 750)
    
    return OperatingCosts(
        fuel_usd=round(fuel, 2),
        crew_usd=round(crew, 2),
        maintenance_usd=round(maintenance, 2),
        landing_fee_usd=round(landing_fee, 2),
        handling_fee_usd=round(handling_fee, 2),
        insurance_usd=round(insurance, 2),
        atc_overflight_usd=round(atc, 2),
        positioning_accommodation_usd=round(positioning, 2),
    )


def _calculate_landing_fee(airport: dict, airframe_icao: str) -> float:
    """Landing fee: MTOW_tonnes × airport-specific per-tonne rate.

    Rate is stored on the Airport node as `landing_fee_usd_per_tonne_mtow`
    (added via scripts/add_landing_fees.py).  Falls back to $10/t if the
    field is absent (conservative mid-range estimate).
    """
    mtow = MTOW_TONNES.get(airframe_icao, 50.0)
    rate = airport.get("landing_fee_usd_per_tonne_mtow") or 10.0
    return mtow * rate


def _calculate_handling_fee(origin: dict, dest: dict, airframe: str, payload_kg: float = 0.0) -> float:
    """Ground handling: load at origin + unload at destination.

    Uses per-airport SGHA-calibrated $/kg rates from airports.json.
    Formula: payload_kg × (origin_rate + dest_rate)
    Fallback rates by airport size if field is absent.
    """
    # Default fallback rate per kg (if airport lacks the field)
    _DEFAULT_RATE = 0.12  # mid-tier international airport

    origin_rate = origin.get("handling_rate_usd_per_kg") or _DEFAULT_RATE
    dest_rate   = dest.get("handling_rate_usd_per_kg")   or _DEFAULT_RATE

    # Minimum floor per turn so very-small payloads still incur a ramp fee
    min_fee = 250 if airframe in ["C208", "K100", "RJ1H"] else 800

    fee = payload_kg * (origin_rate + dest_rate)
    return max(fee, min_fee)


def _estimate_aircraft_value(airframe_icao: str) -> float:
    """Rough aircraft market value for insurance calc."""
    values = {
        "B77L": 80000000,  # $80M
        "MD11": 45000000,  # $45M
        "A306": 35000000,  # $35M
        "A333": 65000000,  # $65M
        "B738": 30000000,  # $30M
        "RJ1H": 10000000,  # $10M
        "C208": 2500000,   # $2.5M
        "K100": 3500000,   # $3.5M
    }
    return values.get(airframe_icao, 40000000)  # Default $40M


def _calculate_atc_charges(
    distance_nm: float,
    origin: dict,
    dest: dict,
    mtow_tonnes: float = 50.0,
) -> float:
    """ATC/overflight charges.

    For Eurocontrol airspace (either endpoint in an ECAC state):
        Service Units = (distance_km / 100) × sqrt(MTOW_t / 50)
        Charge (USD)  = SU × 83   (≈ Eurocontrol €77.08/SU × 1.078 EUR/USD)

    For transatlantic/non-Eurocontrol routes that cross Eurocontrol airspace
    (e.g. KJFK→EGLL) we apply the full Eurocontrol formula because the en-route
    charge is levied for the portion flown inside ECAC — we conservatively apply
    it to the full distance as a proxy.

    For pure non-Eurocontrol routes a flat per-km regional rate is used.
    """
    import math

    distance_km = distance_nm * 1.852
    origin_cc = origin.get("country_code", "US")
    dest_cc   = dest.get("country_code", "US")

    # Use Eurocontrol formula if either end is in Eurocontrol airspace
    if origin_cc in EUROCONTROL_COUNTRY_CODES or dest_cc in EUROCONTROL_COUNTRY_CODES:
        service_units = (distance_km / 100.0) * math.sqrt(max(mtow_tonnes, 1.0) / 50.0)
        return round(service_units * 83.0, 2)   # USD equivalent of €77.08/SU

    # Non-Eurocontrol: flat regional rate for dominant airspace
    # Use origin country as proxy for the dominant airspace charged
    rate = ATC_FLAT_USD_PER_KM.get(origin_cc)
    if rate is None:
        rate = ATC_FLAT_USD_PER_KM.get(dest_cc, 0.12)  # generic fallback $0.12/km
    return round(distance_km * rate, 2)
