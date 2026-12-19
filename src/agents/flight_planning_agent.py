"""
FlightPlanningAgent — Agentic flight scheduler (MCP edition).

Reads AVAILABLE cargo jobs and active aircraft from the graph via MCP,
then lets Claude plan flights station-by-station using the
create_planned_flight tool.

Output: Flight nodes with DEPARTS_FROM, ARRIVES_AT, OPERATED_BY,
        and CARRIES relationships — one node per planned flight.
"""

from __future__ import annotations

import json
import logging
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from src.knowledge_graph.graph_client import GraphClient
from src.knowledge_graph.schema import DecisionLogNode, Labels
from src.llm import LLMModel, create_llm_client
from src.mcp.client import MCPToolClient
from src.tools.payload_range import route_capability
from src.tools.contracts import contract_by_id, contract_flight_revenue
from src.tools.flight_calculator import (
    haversine_nm, estimate_fuel_cost, net_profit, calculate_total_profit, max_payload_kg,
    calculate_revenue,
)

log = logging.getLogger(__name__)

YAML_PATH  = Path(__file__).parent / "definitions" / "flight_planning.yaml"
AGENT_NAME = "FlightPlanningAgent"
MODEL      = LLMModel.HAIKU


def _load_system_prompt() -> str:
    text   = YAML_PATH.read_text(encoding="utf-8")
    marker = "  system_prompt: |"
    start  = text.index(marker) + len(marker)
    lines  = []
    for line in text[start:].splitlines():
        if line == "" or line.startswith("    "):
            lines.append(line[4:])
        else:
            break
    return "\n".join(lines).strip()


def _build_station_prompt(
    station:      str,
    aircraft:     list[dict],
    jobs_by_dest: dict[str, list[dict]],
    ap_map:       dict[str, dict],
    run_id:       str,
) -> str:
    o_ap = ap_map.get(station, {})

    lines = [
        f"Plan cargo flights departing from {station} using the create_planned_flight tool.",
        f"",
        f"run_id for ALL tool calls: {run_id}",
        f"",
        f"AIRCRAFT AT {station}:",
    ]
    for ac in aircraft:
        lines.append(
            f"  {ac['name']} ({ac['airframe']}): "
            f"max-payload range {ac['range_nm']}nm  capacity {ac['max_kg']}kg  "
            f"burn {ac.get('fuel_burn_kg_hr', '?')}kg/hr"
        )

    lines += ["", f"CARGO WAITING AT {station} — profitability by destination:"]

    for dest_icao, dest_jobs in sorted(jobs_by_dest.items()):
        d_ap = ap_map.get(dest_icao, {})
        nm: float = 0.0
        if o_ap.get("lat") and d_ap.get("lat"):
            nm = haversine_nm(o_ap["lat"], o_ap["lon"], d_ap["lat"], d_ap["lon"])

        total_kg = sum(j.get("weight_kg") or 0 for j in dest_jobs)

        # Recalculate revenue live using the tiered yield model (not stored snapshots)
        o_cc = o_ap.get("country_code")
        d_cc = d_ap.get("country_code")

        def _live_revenue(j: dict) -> float:
            if j.get("contract_id"):        # priced per aircraft below
                return float(j.get("revenue_usd") or 0)
            return calculate_revenue(
                weight_kg    = j.get("weight_kg") or 0,
                distance_nm  = nm,
                cargo_type   = j.get("cargo_type", "general_freight"),
                demand_index = int(j.get("demand_index") or 50),
                rate_jitter  = float(j.get("rate_jitter") or 1.0),
                origin_country = o_cc,
                dest_country   = d_cc,
            )

        total_revenue = sum(_live_revenue(j) for j in dest_jobs)
        contract_jobs = [j for j in dest_jobs if j.get("contract_id")]
        perkg_revenue = sum(_live_revenue(j) for j in dest_jobs if not j.get("contract_id"))

        lines.append(
            f"\n  → {dest_icao}  {nm:.0f}nm  "
            f"{len(dest_jobs)} job(s)  {total_kg:.0f}kg  ${total_revenue:.0f} revenue"
        )
        for j in dest_jobs:
            rev = _live_revenue(j)
            tag = ""
            if j.get("contract_id"):
                c = contract_by_id(j["contract_id"])
                tag = (f"  CONTRACT {j['contract_id']} ({c['customer'] if c else '?'})"
                       f" — {j.get('description') or ''}; paid per block hour, revenue varies by aircraft")
            lines.append(
                f"    job_id:{j['job_id']}  {j['cargo_type']}  "
                f"{j.get('weight_kg', 0):.0f}kg  ${rev:.0f}{tag}"
            )

        # Per-aircraft profitability analysis for this route
        if nm > 0:
            lines.append(f"    Profitability per aircraft option:")
            for ac in aircraft:
                burn = ac.get("fuel_burn_kg_hr")
                if not burn or not ac.get("range_nm"):
                    continue
                cap = route_capability({**ac, "airframe_icao": ac["airframe"]}, nm, o_ap, d_ap)
                if cap["status"] == "out_of_range":
                    lines.append(f"      {ac['name']}: OUT OF RANGE (beyond ferry range)")
                    continue
                if cap["status"] == "uneconomic":
                    lines.append(
                        f"      {ac['name']}: NOT VIABLE — beyond {ac['range_nm']}nm max-payload range, "
                        f"only {cap['max_payload_kg']:,}kg possible (break-even {cap.get('breakeven_kg')}kg)"
                    )
                    continue
                limited = ""
                if cap.get("airport_limited"):
                    limited = f"  [PAYLOAD-LIMITED: {cap['airport_limited']} limit]"
                elif cap["status"] == "payload_limited":
                    limited = f"  [PAYLOAD-LIMITED beyond {ac['range_nm']}nm]"
                route_max = max_payload_kg(
                    distance_nm     = nm,
                    airframe_icao   = ac["airframe"],
                    fuel_burn_kg_hr = burn,
                    mtow_kg         = ac.get("mtow_kg"),
                    mlw_kg          = ac.get("mlw_kg"),
                    oew_kg          = ac.get("oew_kg"),
                    mzfw_kg         = ac.get("mzfw_kg"),
                    fallback_max_kg = ac.get("max_kg"),
                    range_nm        = ac.get("range_nm"),
                    fuel_capacity_kg= ac.get("fuel_capacity_kg"),
                    origin_airport  = o_ap,
                    dest_airport    = d_ap,
                )
                # Use airport-specific fuel price if available
                departure_fuel_price = o_ap.get("fuel_price_usd_per_kg")
                fuel_cost = estimate_fuel_cost(nm, burn, ac["airframe"], departure_fuel_price)

                # Contract loads are re-priced for this aircraft (block-hour basis)
                ac_revenue = perkg_revenue
                for j in contract_jobs:
                    c = contract_by_id(j["contract_id"])
                    if c and ac.get("newsky_code") in c["aircraft_types"]:
                        ac_revenue += contract_flight_revenue(
                            c, nm, burn, ac["airframe"], o_ap, d_ap,
                            min(j.get("weight_kg") or 0, route_max))

                # Calculate realistic profit with ALL operating costs
                profit_usd, costs = calculate_total_profit(
                    ac_revenue, nm, burn, ac["airframe"], departure_fuel_price,
                    origin_airport=o_ap,
                    dest_airport=d_ap,
                    payload_kg=min(total_kg, route_max),
                )
                profit_pnm = round(profit_usd / nm, 2) if nm > 0 else 0.0

                # Verdict.  A loss-making leg is still worth flying when it is a
                # BACKHAUL: the aircraft is away from its home base, the leg
                # takes it closer to home, and carrying this cargo loses less
                # than flying the same leg empty (which it must do anyway).
                if contract_jobs and cap["status"] == "contract":
                    verdict = f"✓ CONTRACT — fly it (contract margin ${profit_usd:+,.0f})"
                elif profit_usd >= 0:
                    verdict = "✓ PROFITABLE"
                else:
                    _, empty = calculate_total_profit(
                        0, nm, burn, ac["airframe"], departure_fuel_price,
                        origin_airport=o_ap, dest_airport=d_ap, payload_kg=0,
                    )
                    empty_loss = empty["total"] if isinstance(empty, dict) else 0.0
                    home = ap_map.get(ac.get("home_base_icao") or "")
                    toward_home = bool(home) and station != home["icao"] and (
                        dest_icao == home["icao"]
                        or haversine_nm(d_ap["lat"], d_ap["lon"], home["lat"], home["lon"])
                        < haversine_nm(o_ap["lat"], o_ap["lon"], home["lat"], home["lon"]))
                    if toward_home and -profit_usd < empty_loss:
                        verdict = (f"✓ BACKHAUL — loses ${-profit_usd:,.0f} but saves "
                                   f"${empty_loss + profit_usd:,.0f} vs flying home empty")
                    else:
                        verdict = "✗ LOSS — DO NOT SCHEDULE"

                # Show fuel-only for comparison, but verdict uses realistic
                fuel_only_profit = ac_revenue - fuel_cost
                lines.append(
                    f"      {ac['name']}: max payload {route_max:,}kg  "
                    f"fuel-only ${fuel_only_profit:+.0f}  realistic ${profit_usd:+.0f}  "
                    f"(${profit_pnm:+.2f}/nm)  {verdict}{limited}"
                )

    lines += [
        "",
        "SCHEDULING RULES (enforced by server — violations will be rejected):",
        "1. range_nm is the range at MAX payload. Beyond it an aircraft may fly only",
        "   with the reduced 'max payload' shown above (PAYLOAD-LIMITED), and never",
        "   where marked NOT VIABLE or OUT OF RANGE.",
        "2. Sum of job weights on one flight MUST be <= the max payload shown for that route.",
        "3. Bundle multiple jobs to the SAME destination onto ONE flight where capacity allows.",
        "4. Each aircraft can only be assigned to ONE flight per planning run.",
        "5. Use the run_id shown above in EVERY create_planned_flight call.",
        "6. Only fly scheduled routes (from the Newsky schedule). Where a route is",
        "   scheduled for specific aircraft types only, use one of those types.",
        "",
        "PROFITABILITY RULE (mandatory):",
        "7. NEVER schedule a flight marked ✗ LOSS. A flight marked ✓ BACKHAUL loses",
        "   money but less than repositioning the aircraft home empty — schedule it",
        "   when the aircraft has no profitable option from its current station.",
        "   If no aircraft can serve a route profitably, skip that destination entirely.",
        "8. CONTRACT loads (✓ CONTRACT) are hourly-contract flying: the customer has",
        "   bought the aircraft's time, so they always pay and must not be left",
        "   behind. Fly each contract load once per cycle on an aircraft of a type",
        "   the contract allows; put no other cargo on that flight.",
        "   When choosing between destinations for a single aircraft, prefer the route",
        "   with the highest net profit per nm (not just highest total revenue).",
        "",
        "After all tool calls, summarise the schedule in 1-2 sentences, noting any",
        "destinations skipped due to unprofitability.",
    ]
    return "\n".join(lines)


class FlightPlanningAgent:

    def __init__(
        self,
        mcp_url: str = "http://localhost:8000/mcp",
        model:   LLMModel = MODEL,
    ) -> None:
        self.mcp           = MCPToolClient(mcp_url)
        self.llm           = create_llm_client()   # LLM_PROVIDER picks Bedrock or Claude
        self.model         = model
        self.system_prompt = _load_system_prompt()
        log.info("%s initialised  model=%s  mcp=%s", AGENT_NAME, model.value, mcp_url)

    def run(
        self,
        gc: GraphClient,
        dt: Optional[datetime] = None,
        region: Optional[str] = None,
    ) -> dict:
        """
        Run the flight planning agent.

        Args:
            gc:     GraphClient instance (for writing the DecisionLog).
            dt:     Reference datetime (defaults to now UTC).
            region: Region(s) to process — one name or a comma-separated list
                    (e.g. 'Europe' or 'Middle East,Africa,South America').
                    If None, all regions are processed.
        """
        if dt is None:
            dt = datetime.now(timezone.utc)
        run_id  = str(uuid.uuid4())
        t_start = datetime.now(timezone.utc)

        region_label = region or "ALL"
        log.info("%s starting — %s  region=%s  run_id=%s",
                 AGENT_NAME, dt.isoformat(), region_label, run_id)
        print(f"[1/4] 📡 Fetching context from MCP …")

        # ── Step 1: Pull context from MCP ─────────────────────────────────────
        jobs     = self.mcp.call_tool("query_available_jobs", {})
        aircraft = self.mcp.call_tool("query_aircraft",       {})
        airports = self.mcp.call_tool("query_airports",       {})

        # Guard: treat non-list MCP responses as empty
        if not isinstance(jobs,     list): jobs     = []
        if not isinstance(aircraft, list): aircraft = []
        if not isinstance(airports, list): airports = []

        print(f"      jobs={len(jobs)}  aircraft={len(aircraft)}  airports={len(airports)}")

        if not jobs:
            log.info("No AVAILABLE jobs — nothing to plan.")
            return {"run_id": run_id, "action": "NO_JOBS", "flights_created": 0}

        ap_map = {ap["icao"]: ap for ap in airports}

        # ── Filter to requested region ────────────────────────────────────────
        if region:
            # One region or a comma-separated list ("Middle East,Africa")
            wanted = {r.strip() for r in region.split(",") if r.strip()}
            region_airports = {
                icao for icao, ap in ap_map.items()
                if ap.get("region") in wanted
                or ("Europe" in wanted and str(ap.get("region", "")).startswith("Europe"))
            }
            jobs     = [j for j in jobs     if j.get("origin_icao") in region_airports]
            aircraft = [a for a in aircraft if a.get("station")     in region_airports]
            if not jobs:
                log.warning("No jobs in region=%s — skipping", region)
                return {"run_id": run_id, "action": "NO_JOBS", "flights_created": 0,
                        "reason": f"no jobs for region={region}"}

        # Group aircraft by their station
        ac_by_station: dict[str, list] = defaultdict(list)
        for ac in aircraft:
            ac_by_station[ac["station"]].append(ac)

        # Group jobs: origin → destination → [jobs]
        jobs_by_origin: dict[str, dict] = defaultdict(lambda: defaultdict(list))
        for job in jobs:
            jobs_by_origin[job["origin_icao"]][job["dest_icao"]].append(job)

        # ── Step 2: Expose only create_planned_flight to Claude ───────────────
        plan_tool = [
            t for t in self.mcp.tool_schemas_for_bedrock()
            if t["toolSpec"]["name"] == "create_planned_flight"
        ]

        # ── Step 3: Per-station Claude tool-use loop ──────────────────────────
        flights_created = 0
        rejected:      list = []
        all_reasoning: list = []

        active_stations = sorted(
            set(ac_by_station.keys()) & set(jobs_by_origin.keys())
        )
        idle_stations = sorted(
            set(ac_by_station.keys()) - set(jobs_by_origin.keys())
        )
        jobs_no_aircraft = sorted(
            set(jobs_by_origin.keys()) - set(ac_by_station.keys())
        )
        print(f"[2/4] 🛫 Stations to plan: {active_stations}")
        log.info("  Stations with aircraft + waiting jobs: %s", active_stations)
        if idle_stations:
            log.info("  Stations with aircraft but NO jobs (idle): %s", idle_stations)
        if jobs_no_aircraft:
            log.info("  Stations with jobs but NO aircraft (stranded): %s", jobs_no_aircraft)
        print(f"[3/4] 🤖 LLM planning loop starting …")

        for station in active_stations:
            prompt = _build_station_prompt(
                station, ac_by_station[station],
                jobs_by_origin[station], ap_map, run_id,
            )
            try:
                text, tool_log = self.llm.invoke_with_tools(
                    user_message  = prompt,
                    tool_executor = self.mcp.call_tool,
                    tools         = plan_tool,
                    system        = self.system_prompt,
                    model         = self.model,
                    max_tokens    = 4096,
                )
            except Exception as exc:
                log.warning("Station %s failed: %s", station, exc)
                continue

            summary = text.splitlines()[0][:120] if text else "done"
            all_reasoning.append(f"{station}: {summary}")
            log.info("  %s → %d tool calls", station, len(tool_log))
            if not tool_log:
                log.warning(
                    "  %s → Claude planned NO flights. Response:\n%s",
                    station, text[:500] if text else "(empty response)"
                )

            for entry in tool_log:
                if entry["tool"] != "create_planned_flight":
                    continue
                result = entry.get("result") or {}
                inp    = entry["input"]
                if isinstance(result, dict) and result.get("success"):
                    flights_created += 1
                    log.info(
                        "    ✓ %s  %s→%s  %s  %.0fnm  %.1fh",
                        result.get("flight_number"),
                        inp.get("origin_icao"), inp.get("dest_icao"),
                        inp.get("aircraft_name"),
                        result.get("distance_nm", 0), result.get("block_hrs", 0),
                    )
                else:
                    error = (result.get("error", "unknown")
                             if isinstance(result, dict) else str(result))
                    log.warning(
                        "    ✗ %s→%s (%s): %s",
                        inp.get("origin_icao"), inp.get("dest_icao"),
                        inp.get("aircraft_name"), error,
                    )
                    rejected.append({**inp, "reject_reason": error})

        # ── Step 4: Write DecisionLog ─────────────────────────────────────────
        cycle_ms = int((datetime.now(timezone.utc) - t_start).total_seconds() * 1000)
        print(f"[4/4] ✅ Done — {flights_created} flights planned, {len(rejected)} rejected, {cycle_ms}ms total")
        combined = " | ".join(all_reasoning)

        log_node = DecisionLogNode(
            run_id=run_id, timestamp=dt.isoformat(),
            agent=AGENT_NAME, action="PLAN_FLIGHTS",
            jobs_created=flights_created, surges=0, expired=0,
            model=self.model.value, reasoning=combined, cycle_ms=cycle_ms,
        )
        gc.upsert_node(Labels.DECISION_LOG, {"run_id": run_id}, log_node.to_props())
        log.info("%s done — %d flights, %d rejected, %dms",
                 AGENT_NAME, flights_created, len(rejected), cycle_ms)

        return {
            "run_id":          run_id,
            "action":          "PLAN_FLIGHTS",
            "agent":           AGENT_NAME,
            "reasoning":       combined,
            "flights_created": flights_created,
            "rejected":        rejected,
            "cycle_ms":        cycle_ms,
        }
