"""
schema.py — NWC Knowledge Graph node type definitions.

Each dataclass maps 1:1 to a Neo4j node label.
  - to_props()   → dict for MERGE / SET Cypher statements
  - from_json()  → construct from airports.json / fleet.json entries

Usage:
    from src.knowledge_graph.schema import Labels, RelTypes, AirportNode, AircraftNode
"""

from __future__ import annotations
from dataclasses import dataclass, asdict, field
from datetime import date, datetime
from typing import ClassVar, Optional


# ── Label & relationship constants ─────────────────────────────────────────────

class Labels:
    """Neo4j node label strings — single source of truth."""
    AIRLINE            = "Airline"
    AIRPORT            = "Airport"
    AIRCRAFT           = "Aircraft"
    CARGO_JOB          = "CargoJob"
    DECISION_LOG       = "DecisionLog"
    FLIGHT             = "Flight"
    OFP                = "OFP"
    WEATHER_REPORT     = "WeatherReport"
    MAINTENANCE_EVENT  = "MaintenanceEvent"
    CREW_MEMBER        = "CrewMember"


class RelTypes:
    """Neo4j relationship type strings — single source of truth."""
    OPERATES             = "OPERATES"            # Airline  → Aircraft
    HAS_HUB              = "HAS_HUB"             # Airline  → Airport
    STATIONED_AT         = "STATIONED_AT"         # Aircraft → Airport
    REQUIRES_MAINTENANCE = "REQUIRES_MAINTENANCE" # Aircraft → MaintenanceEvent
    CONNECTS             = "CONNECTS"             # Airport  → Airport
    HAS_WEATHER          = "HAS_WEATHER"          # Airport  → WeatherReport
    DEPARTS_FROM         = "DEPARTS_FROM"         # Flight   → Airport
    ARRIVES_AT           = "ARRIVES_AT"           # Flight   → Airport
    HAS_OFP              = "HAS_OFP"             # Flight   → OFP
    CARRIES              = "CARRIES"              # Flight   → CargoJob
    OPERATED_BY          = "OPERATED_BY"          # Flight   → Aircraft
    ORIGINATES_AT        = "ORIGINATES_AT"        # CargoJob → Airport
    DESTINED_FOR         = "DESTINED_FOR"         # CargoJob → Airport
    BASED_AT             = "BASED_AT"             # CrewMember → Airport
    QUALIFIED_FOR        = "QUALIFIED_FOR"        # CrewMember → Aircraft (type)
    ASSIGNED_TO          = "ASSIGNED_TO"          # CrewMember → Flight


# ── Node dataclasses ───────────────────────────────────────────────────────────

@dataclass
class AirlineNode:
    """Singleton — one node representing New Wave Cargo."""
    icao:           str = "NWC"
    name:           str = "New Wave Cargo"
    hub_icao:       str = "EGNX"
    operation_type: str = "cargo"
    LABEL: ClassVar[str] = Labels.AIRLINE

    def to_props(self) -> dict: return asdict(self)


@dataclass
class AirportNode:
    """Seeded from data/airports.json. Primary anchor node in the graph."""
    icao:                str
    name:                str
    city:                str
    country:             str
    country_code:        str
    region:              str
    lat:                 float
    lon:                 float
    timezone:            str
    utc_offset_hrs:      float
    node_role:           str
    is_hub:              bool
    cargo_terminal:      bool
    customs_h24:         bool
    cold_chain:          bool
    dangerous_goods:     bool
    max_acft_code:       str
    customs_union:       str
    operating_hours:     str
    annual_cargo_tonnes: Optional[int]   = None
    cargo_demand_index:  Optional[int]   = None
    typical_cargo_types: list[str]       = field(default_factory=list)
    slots:               Optional[int]   = None
    ground_handler:      Optional[str]   = None
    notes:               Optional[str]   = None
    fuel_price_usd_per_kg: Optional[float] = None  # Jet A-1 market price at this airport (USD/kg)
    airport_id:          Optional[int]   = None     # 2-digit unique ID: used in flight numbers NWC{orig_id}{dest_id}
    landing_fee_usd_per_tonne_mtow: Optional[float] = None
    handling_rate_usd_per_kg:       Optional[float] = None
    # Take-off / landing performance inputs (see src/tools/takeoff_performance.py)
    elevation_ft:        Optional[int]   = None
    longest_runway_ft:   Optional[int]   = None
    monthly_max_temp_c:  list[float]     = field(default_factory=list)  # Jan..Dec mean daily max
    terrain_limited:     bool            = False
    LABEL: ClassVar[str] = Labels.AIRPORT

    def to_props(self) -> dict: return asdict(self)

    @classmethod
    def from_json(cls, d: dict) -> "AirportNode":
        return cls(
            icao=d["icao"], name=d["name"], city=d["city"],
            country=d["country"], country_code=d["country_code"],
            region=d["region"], lat=d["lat"], lon=d["lon"],
            timezone=d["timezone"], utc_offset_hrs=d["utc_offset_hrs"],
            node_role=d["node_role"], is_hub=d["is_hub"],
            cargo_terminal=d.get("cargo_terminal", False),
            customs_h24=d.get("customs_h24", False),
            cold_chain=d.get("cold_chain", False),
            dangerous_goods=d.get("dangerous_goods", False),
            max_acft_code=d.get("max_acft_code", "C"),
            customs_union=d.get("customs_union", "OTHER"),
            operating_hours=d.get("operating_hours", "H24"),
            annual_cargo_tonnes=d.get("annual_cargo_tonnes"),
            cargo_demand_index=d.get("cargo_demand_index"),
            typical_cargo_types=d.get("typical_cargo_types", []),
            slots=d.get("slots"), ground_handler=d.get("ground_handler"),
            notes=d.get("notes"),
            fuel_price_usd_per_kg=d.get("fuel_price_usd_per_kg"),
            airport_id=d.get("airport_id"),
            landing_fee_usd_per_tonne_mtow=d.get("landing_fee_usd_per_tonne_mtow"),
            handling_rate_usd_per_kg=d.get("handling_rate_usd_per_kg"),
            elevation_ft=d.get("elevation_ft"),
            longest_runway_ft=d.get("longest_runway_ft"),
            monthly_max_temp_c=d.get("monthly_max_temp_c", []),
            terrain_limited=d.get("terrain_limited", False),
        )



@dataclass
class AircraftNode:
    """Seeded from data/fleet.json. Moves between airports, operates flights."""
    name:                    str
    status:                  str                     # active | retired
    airframe_icao:           str                     # MD11, B77F, B738, RJ1H …
    airframe_name:           str
    leased_since:            Optional[str]   = None  # ISO date
    fleet_id:                Optional[str]   = None  # e.g. M11, M21, B01, T11 — used in callsign NWC{fleet_id}
    engine_variant:          Optional[str]   = None  # e.g. GE, PW, CF6, RB211 — for MD-11 distinguishes M1x vs M2x
    newsky_id:               Optional[str]   = None  # NewSky aircraft instance ID
    newsky_code:             Optional[str]   = None  # NewSky UI display code (e.g. RJ1HQT)
    simbrief_profile_id:     Optional[str]   = None
    oew_kg:                  Optional[int]   = None
    mzfw_kg:                 Optional[int]   = None
    mtow_kg:                 Optional[int]   = None
    mlw_kg:                  Optional[int]   = None
    max_cargo_volume_m3:     Optional[float] = None
    max_cargo_weight_kg:     Optional[int]   = None
    range_nm:                Optional[int]   = None  # range at MAX payload (manufacturer figure)
    fuel_capacity_kg:        Optional[int]   = None  # usable fuel, kg
    home_base_icao:          Optional[str]   = None  # fleet.json station_icao — where the aircraft returns
    fuel_burn_kg_hr:         Optional[int]   = None
    wear_pct:                Optional[float] = None
    maintenance_status:      Optional[str]   = None
    hours_since_maintenance: Optional[float] = None
    lifetime_flights:        Optional[int]   = None
    completed_flights:       Optional[int]   = None
    flight_hours:            Optional[float] = None
    last_flight:             Optional[str]   = None  # ISO datetime
    LABEL: ClassVar[str] = Labels.AIRCRAFT

    def to_props(self) -> dict: return asdict(self)

    @classmethod
    def from_json(cls, d: dict) -> "AircraftNode":
        # Supports both flat format (current fleet.json) and legacy nested format.
        af = d.get("airframe", {})
        wt = d.get("weights_kg", {})
        cg = d.get("cargo", {})
        ec = d.get("economics", {})
        co = d.get("condition", {})
        fl = d.get("flights", {})
        last = d.get("last_flight") or fl.get("last_flight")
        return cls(
            name=d["name"], status=d["status"],
            airframe_icao=d.get("airframe_icao") or af.get("icao", ""),
            airframe_name=d.get("airframe_name") or af.get("name", ""),
            leased_since=d.get("leased_since"),
            fleet_id=d.get("fleet_id"),
            engine_variant=d.get("engine_variant"),
            newsky_id=d.get("newsky_id"),
            newsky_code=d.get("newsky_code"),
            simbrief_profile_id=d.get("simbrief_profile_id"),
            oew_kg=d.get("oew_kg") or wt.get("oew"),
            mzfw_kg=d.get("mzfw_kg") or wt.get("mzfw"),
            mtow_kg=d.get("mtow_kg") or wt.get("mtow"),
            mlw_kg=d.get("mlw_kg") or wt.get("mlw"),
            max_cargo_volume_m3=d.get("max_cargo_volume_m3") or cg.get("max_volume_m3"),
            max_cargo_weight_kg=d.get("max_cargo_weight_kg") or cg.get("max_weight_kg"),
            range_nm=d.get("range_nm") or ec.get("range_nm"),
            fuel_capacity_kg=d.get("fuel_capacity_kg") or ec.get("fuel_capacity_kg"),
            home_base_icao=d.get("home_base_icao") or d.get("station_icao"),
            fuel_burn_kg_hr=d.get("fuel_burn_kg_hr") or ec.get("fuel_burn_kg_hr"),
            wear_pct=d.get("wear_pct") or co.get("wear_pct"),
            maintenance_status=d.get("maintenance_status") or co.get("maintenance_status"),
            hours_since_maintenance=d.get("hours_since_maintenance") or co.get("hours_since_maintenance"),
            lifetime_flights=d.get("lifetime_flights") or fl.get("lifetime"),
            completed_flights=d.get("completed_flights") or fl.get("completed"),
            flight_hours=d.get("flight_hours") or fl.get("hours"),
            last_flight=last["date"] if isinstance(last, dict) else last,
        )


@dataclass
class CargoJobNode:
    """Created by CargoJobGenerationAgent. Linked to origin/destination airports."""
    job_id:             str
    cargo_type:         str
    weight_kg:          float
    volume_m3:          float
    revenue_usd:        float          # snapshot at creation — use only for DELIVERED/historical jobs
    status:             str            # AVAILABLE|ASSIGNED|IN_TRANSIT|DELIVERED|EXPIRED
    created_at:         str            # ISO datetime
    expires_at:         str            # ISO datetime (48h window)
    # Fields needed to recalculate revenue on read with current yield rates:
    rate_jitter:        float          = 1.0   # per-job market noise frozen at creation (0.95–1.05)
    demand_index:       int            = 50    # origin airport cargo_demand_index at creation
    assigned_flight_id: Optional[str] = None
    run_id:             Optional[str] = None  # links back to DecisionLog.run_id
    contract_id:        Optional[str] = None  # set on hourly-contract loads (data/contracts.json)
    description:        Optional[str] = None  # what a contract load is, for display
    LABEL: ClassVar[str] = Labels.CARGO_JOB

    def to_props(self) -> dict: return asdict(self)


@dataclass
class DecisionLogNode:
    """One entry per cargo cycle run — records who triggered it and why."""
    run_id:         str          # UUID — same value stamped on all CargoJob.run_id
    timestamp:      str          # ISO datetime
    agent:          str          # "script" | "CargoJobAgent"
    action:         str          # "RUN_CYCLE" | "GENERATE" | "SKIP"
    jobs_created:   int
    surges:         int
    expired:        int
    model:          Optional[str] = None   # LLM model (None for script)
    reasoning:      Optional[str] = None   # Claude's explanation (None for script)
    cycle_ms:       Optional[int] = None   # wall-clock execution time
    region_summary: Optional[str] = None   # JSON snapshot — survives job expiry
    LABEL: ClassVar[str] = Labels.DECISION_LOG

    def to_props(self) -> dict: return asdict(self)


@dataclass
class FlightNode:
    """Created by FlightPlanningAgent. Links aircraft, crew, cargo, and airports."""
    flight_id:        str
    flight_number:    str
    status:           str              # PLANNED|BOARDING|AIRBORNE|LANDED|CANCELLED
    origin_icao:      str
    destination_icao: str
    scheduled_dep:    str              # ISO datetime
    scheduled_arr:    str              # ISO datetime
    distance_nm:      float
    aircraft_name:    Optional[str]   = None  # FK → Aircraft.name
    actual_dep:       Optional[str]   = None
    actual_arr:       Optional[str]   = None
    block_fuel_kg:    Optional[float] = None
    payload_kg:       Optional[float] = None
    alternate_icao:   Optional[str]   = None
    ofp_id:           Optional[str]   = None
    LABEL: ClassVar[str] = Labels.FLIGHT

    def to_props(self) -> dict: return asdict(self)


@dataclass
class OFPNode:
    """SimBrief Operational Flight Plan. Attached to a FlightNode via HAS_OFP."""
    ofp_id:              str
    block_fuel_kg:       float
    trip_fuel_kg:        float
    contingency_fuel_kg: float
    alternate_fuel_kg:   float
    reserve_fuel_kg:     float
    taxi_fuel_kg:        float
    payload_kg:          float
    zfw_kg:              float
    tow_kg:              float
    ldw_kg:              float
    cruise_altitude:     str
    cruise_mach:         float
    route_string:        str
    generated_at:        str           # ISO datetime
    LABEL: ClassVar[str] = Labels.OFP

    def to_props(self) -> dict: return asdict(self)


@dataclass
class WeatherReportNode:
    """Written by WeatherIntelligenceAgent every 60 min. Overwrites previous report."""
    report_id:       str               # "{icao}_{timestamp}"
    icao:            str
    metar:           str
    flight_category: str               # VFR | MVFR | IFR | LIFR
    wind_dir_deg:    Optional[int]   = None
    wind_speed_kt:   Optional[int]   = None
    visibility_m:    Optional[int]   = None
    ceiling_ft:      Optional[int]   = None
    temperature_c:   Optional[float] = None
    pressure_hpa:    Optional[float] = None
    phenomena:       list[str]       = field(default_factory=list)
    taf:             Optional[str]   = None
    recorded_at:     Optional[str]   = None  # ISO datetime
    LABEL: ClassVar[str] = Labels.WEATHER_REPORT

    def to_props(self) -> dict: return asdict(self)


@dataclass
class MaintenanceEventNode:
    """Created by MaintenanceAgent. Always linked: (Aircraft)-[:REQUIRES_MAINTENANCE]->."""
    event_id:       str
    aircraft_name:  str                # denormalised FK → Aircraft.name
    event_type:     str                # A_CHECK|B_CHECK|C_CHECK|AOG|UNSCHEDULED
    description:    str
    status:         str                # SCHEDULED|IN_PROGRESS|COMPLETED|DEFERRED
    scheduled_date: str                # ISO date
    completed_date: Optional[str]   = None
    downtime_hrs:   Optional[float] = None
    cost_usd:       Optional[float] = None
    provider:       Optional[str]   = None
    LABEL: ClassVar[str] = Labels.MAINTENANCE_EVENT

    def to_props(self) -> dict: return asdict(self)


@dataclass
class CrewMemberNode:
    """Managed by CrewManagementAgent. Seeded from data/crew.json (TBD)."""
    crew_id:        str
    name:           str
    role:           str                # CAPTAIN | FIRST_OFFICER | LOADMASTER
    license_number: str
    hours_total:    float
    hours_last_28:  float
    hours_last_90:  float
    qualifications: list[str]       = field(default_factory=list)  # airframe ICAO codes
    rest_until:     Optional[str]   = None  # ISO datetime — mandatory rest window
    LABEL: ClassVar[str] = Labels.CREW_MEMBER

    def to_props(self) -> dict: return asdict(self)
