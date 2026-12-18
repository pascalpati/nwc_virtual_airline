"""Hourly (ACMI-style) flying contracts — data/contracts.json.

On a contract leg the customer buys the aircraft's time, not cargo by the
kilo.  NWC is paid its own aircraft-time costs (lease, crew, maintenance,
insurance) plus a fixed margin, and the customer reimburses the costs it
"passes through" (fuel, landing, handling, air-traffic charges).

So, whatever the load:
    revenue = pass_through_costs + aircraft_time_costs × (1 + margin)
    profit  = aircraft_time_costs × margin

Per-kg cargo jobs are not generated on contract legs; the cargo job
generator creates one contract job per leg per cycle instead, which carries
contract_id so revenue can be priced for whichever aircraft flies it.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Optional

CONTRACTS_FILE = Path(__file__).resolve().parents[2] / "data" / "contracts.json"

# opex breakdown keys (calculate_total_profit) the airline itself bears
AIRCRAFT_TIME_COSTS = ("crew", "maintenance", "insurance", "positioning_accommodation")


@lru_cache(maxsize=1)
def load_contracts() -> list[dict]:
    if not CONTRACTS_FILE.exists():
        return []
    return json.loads(CONTRACTS_FILE.read_text(encoding="utf-8")).get("contracts", [])


def contract_by_id(contract_id: str) -> Optional[dict]:
    return next((c for c in load_contracts() if c["id"] == contract_id), None)


def contract_leg(dep: str, arr: str) -> Optional[tuple[dict, dict]]:
    """(contract, leg) flying dep→arr, or None."""
    for c in load_contracts():
        for leg in c["legs"]:
            if leg["dep"] == dep and leg["arr"] == arr:
                return c, leg
    return None


def is_contract_type(dep: str, arr: str, newsky_code: Optional[str]) -> bool:
    """True when dep→arr is a contract leg the given aircraft type may fly."""
    hit = contract_leg(dep, arr)
    return bool(hit) and (not newsky_code or newsky_code in hit[0]["aircraft_types"])


def contract_revenue_usd(contract: dict, costs: dict) -> float:
    """Revenue for one contract flight, from its opex breakdown."""
    pricing = contract["pricing"]
    margin = float(pricing["margin_pct"]) / 100.0
    passed = sum(float(costs.get(k) or 0) for k in pricing["pass_through"])
    own = sum(float(costs.get(k) or 0) for k in AIRCRAFT_TIME_COSTS)
    return round(passed + own * (1 + margin), 2)


def contract_flight_revenue(contract: dict, distance_nm: float, fuel_burn_kg_hr: float,
                            airframe_icao: str, origin: dict, dest: dict,
                            payload_kg: float = 0.0) -> float:
    """Price one contract flight for the aircraft that flies it."""
    from src.tools.flight_calculator import calculate_total_profit
    _, costs = calculate_total_profit(
        0, distance_nm, fuel_burn_kg_hr, airframe_icao,
        origin.get("fuel_price_usd_per_kg"), origin_airport=origin,
        dest_airport=dest, payload_kg=payload_kg)
    return contract_revenue_usd(contract, costs)
