"""
takeoff_performance.py — Airport-specific take-off and landing weight limits.

An aircraft can only leave at its certified MTOW on a long runway, near sea
level, on a cool day.  At high or hot airports the air is thin: wings make
less lift, engines make less thrust and tyres spin faster, so the maximum
take-off weight drops.  This module turns airport data (elevation, longest
runway, monthly temperature, terrain) into a weight limit for each aircraft.

Limits modelled (the lowest one wins):
  1. Field length   take-off distance grows with W² / (air density × thrust);
                    the certified runway length at MTOW, sea level, ISA is
                    scaled to this runway and this air.
  2. Climb          the aircraft must meet the one-engine-out climb gradient;
                    available thrust falls with altitude and temperature, and
                    terrain around the airport demands a steeper climb.
  3. Tyre speed     lift-off groundspeed rises as density falls; tyres are
                    rated to a maximum groundspeed.
  4. Landing        landing distance grows with W / density at the destination.

Not modelled: wind, runway slope, wet/contaminated runways, brake energy,
pavement strength and anti-ice.  Thrust is flat-rated to ISA+15 °C and lapses
~1 %/°C above it.  Reference field lengths and speeds are approximate values
read from manufacturer airport-planning charts; this is a physics-based
approximation, not an airline take-off performance calculation.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Optional

# Per airframe ICAO type:
#   tofl_ft   certified take-off field length at MTOW, sea level, ISA (approx.)
#   lfl_ft    certified landing field length at MLW, sea level (approx.)
#   vlof_kt   lift-off speed (IAS) at MTOW (approx.)
#   tyre_kt   tyre groundspeed rating (225 mph = 195 kt, 235 mph = 204 kt)
#   climb_margin  climb-limited weight / MTOW at sea level ISA (excess thrust)
AIRCRAFT_PERFORMANCE: dict[str, dict] = {
    "B77L": dict(tofl_ft=10500, lfl_ft=6200, vlof_kt=180, tyre_kt=204, climb_margin=1.30),
    "MD11": dict(tofl_ft=10300, lfl_ft=6900, vlof_kt=185, tyre_kt=204, climb_margin=1.25),
    "B738": dict(tofl_ft=7600,  lfl_ft=5500, vlof_kt=160, tyre_kt=195, climb_margin=1.35),
    "RJ1H": dict(tofl_ft=5800,  lfl_ft=4600, vlof_kt=125, tyre_kt=195, climb_margin=1.40),
}

FLAT_RATING_ISA_DEV_C: float = 15.0   # engines hold full thrust up to ISA+15
THRUST_LOSS_PER_C:     float = 0.01   # ~1 % per °C above the flat-rating point
THRUST_LAPSE_EXP:      float = 0.8    # take-off thrust ∝ pressure_ratio ** 0.8
TERRAIN_CLIMB_FACTOR:  float = 0.92   # steeper obstacle-clearance gradient


def atmosphere(elevation_ft: float, oat_c: float) -> dict:
    """Pressure ratio δ, density ratio σ and ISA deviation at an airport."""
    h = max(elevation_ft or 0.0, 0.0)
    delta = (1 - 6.8756e-6 * h) ** 5.2559
    isa_c = 15.0 - 1.98 * h / 1000
    sigma = delta / ((oat_c + 273.15) / 288.15)
    return {"delta": delta, "sigma": sigma, "isa_dev_c": oat_c - isa_c}


def airport_temperature_c(airport: dict, when: Optional[datetime] = None,
                          oat_c: Optional[float] = None) -> float:
    """Live temperature if given, else the airport's mean daily max for the month."""
    if oat_c is not None:
        return float(oat_c)
    temps = airport.get("monthly_max_temp_c") or []
    month = (when or datetime.now(timezone.utc)).month
    if len(temps) == 12:
        return float(temps[month - 1])
    return 15.0 - 1.98 * (airport.get("elevation_ft") or 0) / 1000 + 10  # ISA+10 fallback


def _thrust_ratio(atm: dict) -> float:
    over = max(0.0, atm["isa_dev_c"] - FLAT_RATING_ISA_DEV_C)
    return atm["delta"] ** THRUST_LAPSE_EXP * max(0.0, 1 - THRUST_LOSS_PER_C * over)


def takeoff_limit_kg(ac: dict, airport: dict, when: Optional[datetime] = None,
                     oat_c: Optional[float] = None) -> Optional[dict]:
    """Maximum take-off weight at this airport, with the limiting factor.

    Returns None when aircraft or airport performance data are missing."""
    perf = AIRCRAFT_PERFORMANCE.get(ac.get("airframe_icao") or ac.get("airframe") or "")
    mtow = ac.get("mtow_kg")
    runway = airport.get("longest_runway_ft")
    if not perf or not mtow or not runway or airport.get("elevation_ft") is None:
        return None
    oat = airport_temperature_c(airport, when, oat_c)
    atm = atmosphere(airport["elevation_ft"], oat)
    thrust = _thrust_ratio(atm)

    field = mtow * math.sqrt(max(runway / perf["tofl_ft"] * atm["sigma"] * thrust, 0.0))
    climb = mtow * perf["climb_margin"] * thrust
    if airport.get("terrain_limited"):
        climb *= TERRAIN_CLIMB_FACTOR
    tyre = mtow * (perf["tyre_kt"] / perf["vlof_kt"]) ** 2 * atm["sigma"]

    limits = {"mtow": float(mtow), "runway": field, "climb": climb, "tyre_speed": tyre}
    factor = min(limits, key=limits.get)
    return {"limit_kg": int(limits[factor]), "limited_by": factor,
            "oat_c": round(oat, 1), "density_ratio": round(atm["sigma"], 3)}


def landing_limit_kg(ac: dict, airport: dict, when: Optional[datetime] = None,
                     oat_c: Optional[float] = None) -> Optional[dict]:
    """Maximum landing weight at this airport (runway length and air density)."""
    perf = AIRCRAFT_PERFORMANCE.get(ac.get("airframe_icao") or ac.get("airframe") or "")
    mlw = ac.get("mlw_kg")
    runway = airport.get("longest_runway_ft")
    if not perf or not mlw or not runway or airport.get("elevation_ft") is None:
        return None
    oat = airport_temperature_c(airport, when, oat_c)
    atm = atmosphere(airport["elevation_ft"], oat)
    field = mlw * runway / perf["lfl_ft"] * atm["sigma"]
    limit = min(float(mlw), field)
    return {"limit_kg": int(limit), "limited_by": "mlw" if limit >= mlw else "runway",
            "oat_c": round(oat, 1)}
