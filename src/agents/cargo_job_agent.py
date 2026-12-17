"""
CargoJobAgent — Agentic daily cargo job generator (MCP edition).

All graph access and job creation goes through the MCP server.
Claude calls generate_cargo_job() as a native tool for each job it decides
to create — the server validates and writes each one.
Python tracks the results and writes the DecisionLog.
"""

from __future__ import annotations

import json, logging, uuid
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from src.knowledge_graph.graph_client import GraphClient
from src.knowledge_graph.schema import DecisionLogNode, Labels
from src.llm import LLMClient, LLMModel
from src.mcp.client import MCPToolClient
from src.agents._cargo_context import build_context_from_mcp, _split_by_region

log = logging.getLogger(__name__)

YAML_PATH  = Path(__file__).parent / "definitions" / "cargo_job_generation.yaml"
AGENT_NAME = "CargoJobAgent"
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


VALID_CARGO_TYPES_STR = (
    "perishables, pharmaceuticals, express_courier, general_freight, "
    "ecommerce, automotive_parts, dangerous_goods, mail_postal, outsize_heavy"
)


def _build_region_prompt(region: str, region_ctx: str, run_id: str) -> str:
    is_eu_sub   = region.startswith("Europe-")
    is_oceania  = region == "Oceania"

    # Rule 1 wording — Europe sub-regions allow cross-sub-region routes
    if is_eu_sub:
        rule_1 = ("1. Origin and destination MUST both be within continental Europe "
                  "(any Europe-* sub-region is fine). No cross-continental routes.")
    elif is_oceania:
        rule_1 = "1. For Oceania/NZ: use ONLY the routes listed under NZ NETWORK below."
    else:
        rule_1 = f"1. Origin and destination MUST both be in {region}. No exceptions."

    route_constraint = (
        "⚠ ROUTE CONSTRAINT — read before making any tool call:\n"
        "   Use ONLY origin→destination pairs from the VALID ROUTES section in the\n"
        "   context below. Any other pair will be REJECTED by the system. Do NOT\n"
        "   invent routes or use general knowledge of airline networks."
    )

    return f"""Create cargo jobs for the {region} region using the generate_cargo_job tool.

run_id for ALL tool calls: {run_id}

{route_constraint}

VALID CARGO TYPES (use ONLY these exact strings):
  {VALID_CARGO_TYPES_STR}

{region_ctx}

Rules:
{rule_1}
2. cargo_type MUST be one of the exact strings above.
3. Airports with open_jobs=0: call generate_cargo_job 2-3 times each.
4. Airports with open_jobs > 0 and demand > 80: call generate_cargo_job once.
5. Airports with open_jobs > 0 and demand ≤ 80: skip.
6. Call generate_cargo_job individually for each job — do not batch.
7. Airports showing aircraft:[-] have no stationed aircraft — they are valid
   DESTINATIONS only; do not use them as origins.

After all tool calls, summarise in one sentence what you created.""".strip()


class CargoJobAgent:

    def __init__(
        self,
        mcp_url: str = "http://localhost:8000/mcp",
        model:   LLMModel = MODEL,
    ) -> None:
        self.mcp           = MCPToolClient(mcp_url)
        self.llm           = LLMClient()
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
        Run the cargo job agent.

        Args:
            gc:     GraphClient instance (for writing the DecisionLog).
            dt:     Reference datetime (defaults to now UTC).
            region: Major region to process — one of 'Europe', 'North America',
                    'Asia', 'Oceania'.  If None, all regions are processed
                    sequentially (legacy behaviour, hits Lambda timeout).
        """
        if dt is None:
            dt = datetime.now(timezone.utc)
        run_id  = str(uuid.uuid4())
        t_start = datetime.now(timezone.utc)

        region_label = region or "ALL"
        log.info("%s starting — %s  region=%s  run_id=%s",
                 AGENT_NAME, dt.isoformat(), region_label, run_id)
        print(f"[1/5] 🔧 Housekeeping via MCP …")

        # ── Step 1: Housekeeping via MCP ──────────────────────────────────────
        _expire_result = self.mcp.call_tool("expire_stale_jobs", {})
        expired = (
            _expire_result.get("expired", 0)
            if isinstance(_expire_result, dict)
            else 0
        )
        self.mcp.call_tool("purge_old_jobs", {"retain_days": 3})
        print(f"      expired={expired}  purge done")

        # ── Step 2: Build context via MCP ─────────────────────────────────────
        print(f"[2/5] 📡 Fetching context from MCP …")
        airports = self.mcp.call_tool("query_airports", {})
        routes   = self.mcp.call_tool("query_routes",   {})
        aircraft = self.mcp.call_tool("query_aircraft", {})

        # Guard: tools return {"error": "..."} on failure — treat as empty lists.
        if not isinstance(airports, list):
            log.warning("query_airports returned non-list: %s", airports)
            airports = []
        if not isinstance(routes, list):
            log.warning("query_routes returned non-list: %s", routes)
            routes = []
        if not isinstance(aircraft, list):
            log.warning("query_aircraft returned non-list: %s", aircraft)
            aircraft = []

        print(f"      airports={len(airports)}  routes={len(routes)}  aircraft={len(aircraft)}")

        if not airports or not routes:
            log.error("No airports or routes available — aborting agent run")
            return {"status": "skipped", "reason": "no airport/route data from MCP"}

        full_context, _ = build_context_from_mcp(airports, routes, aircraft, dt)
        region_contexts = _split_by_region(full_context)

        # ── Filter to the requested major region ──────────────────────────────
        # 'Europe' matches all Europe-* sub-regions; others match exactly.
        if region:
            if region == "Europe":
                region_contexts = {k: v for k, v in region_contexts.items()
                                   if k.startswith("Europe")}
            else:
                region_contexts = {k: v for k, v in region_contexts.items()
                                   if k == region}
            if not region_contexts:
                log.warning("No sub-regions matched for region=%s — skipping", region)
                return {"status": "skipped", "reason": f"no data for region={region}"}

        print(f"[3/5] 🗺  Regions to process: {list(region_contexts.keys())}")

        # ── Step 3: Expose only generate_cargo_job to Claude ─────────────────
        gen_tool = [
            t for t in self.mcp.tool_schemas_for_bedrock()
            if t["toolSpec"]["name"] == "generate_cargo_job"
        ]

        # ── Step 4: Per-region Claude tool-use loop ───────────────────────────
        jobs_created = 0
        rejected: list = []
        all_reasoning: list = []
        reg_snap: dict = defaultdict(lambda: {"jobs": 0, "types": defaultdict(int)})

        print(f"[4/5] 🤖 LLM tool-use loop starting …")
        for region, region_ctx in region_contexts.items():
            print(f"      → {region} …")
            prompt = _build_region_prompt(region, region_ctx, run_id)
            try:
                text, tool_log = self.llm.invoke_with_tools(
                    user_message  = prompt,
                    tool_executor = self.mcp.call_tool,
                    tools         = gen_tool,
                    system        = self.system_prompt,
                    model         = self.model,
                    tool_choice   = {"any": {}},   # force ≥1 tool call; prevents planning monologue
                    max_tokens    = 4096,
                )
            except Exception as exc:
                log.warning("Region %s failed: %s", region, exc)
                continue

            summary = text.splitlines()[0][:120] if text else "done"
            all_reasoning.append(f"{region}: {summary}")
            log.info("  %s → %d tool calls", region, len(tool_log))
            if not tool_log:
                log.warning(
                    "  %s → Claude made NO tool calls. Full response:\n%s",
                    region, text[:800] if text else "(empty response)"
                )

            region_created  = 0
            region_rejected = 0
            for entry in tool_log:
                if entry["tool"] != "generate_cargo_job":
                    continue
                result = entry.get("result") or {}
                inp    = entry["input"]
                if isinstance(result, dict) and result.get("success"):
                    jobs_created += 1
                    region_created += 1
                    cargo_type = inp.get("cargo_type", "unknown")
                    reg_snap[region]["jobs"] += 1
                    reg_snap[region]["types"][cargo_type] += 1
                else:
                    error = result.get("error", "unknown") if isinstance(result, dict) else str(result)
                    log.warning("  ✗ Rejected %s→%s  %s kg  [%s]: %s",
                                inp.get("origin_icao"), inp.get("dest_icao"),
                                inp.get("weight_kg", "?"), inp.get("cargo_type", "?"), error)
                    rejected.append({**inp, "reject_reason": error})
                    region_rejected += 1

            log.info("  %s summary — created: %d  rejected: %d",
                     region, region_created, region_rejected)
            print(f"         ✓ {region}: {region_created} created, {region_rejected} rejected")

        # ── Step 5: Write DecisionLog (direct — internal audit record) ────────
        cycle_ms = int((datetime.now(timezone.utc) - t_start).total_seconds() * 1000)
        region_summary = json.dumps({
            r: {"jobs": v["jobs"], "types": dict(v["types"])}
            for r, v in reg_snap.items()
        })
        combined_reasoning = " | ".join(all_reasoning)

        log_node = DecisionLogNode(
            run_id=run_id, timestamp=dt.isoformat(),
            agent=AGENT_NAME, action="GENERATE",
            jobs_created=jobs_created, surges=0, expired=expired,
            model=self.model.value, reasoning=combined_reasoning,
            cycle_ms=cycle_ms, region_summary=region_summary,
        )
        gc.upsert_node(Labels.DECISION_LOG, {"run_id": run_id}, log_node.to_props())
        print(f"[5/5] ✅ Done — {jobs_created} jobs created, {len(rejected)} rejected, {cycle_ms}ms total")
        log.info("%s done — %d jobs, %d rejected, %dms",
                 AGENT_NAME, jobs_created, len(rejected), cycle_ms)

        return {
            "run_id": run_id, "action": "GENERATE", "agent": AGENT_NAME,
            "reasoning": combined_reasoning, "jobs_created": jobs_created,
            "rejected": rejected, "expired": expired, "cycle_ms": cycle_ms,
        }
