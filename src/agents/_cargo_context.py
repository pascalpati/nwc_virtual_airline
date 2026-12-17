"""
_cargo_context.py — Context builder and job validator for CargoJobAgent.

Builds a compact text block Claude uses to reason about job generation,
and validates Claude's proposals against business rules before execution.
"""

from __future__ import annotations
from datetime import datetime
from src.knowledge_graph.graph_client import GraphClient
from src.tools.cargo_job_tool import NZ_ROUTE_MAP, NZ_AIRPORT_ICAOS, EXPIRY_HOURS

VALID_CARGO_TYPES = set(EXPIRY_HOURS.keys())

# ── Europe sub-region mapping ─────────────────────────────────────────────────
# Splits 21 European airports into 4 groups so each Claude call stays small.
# Cross-sub-region routes are ALLOWED (all still within continental Europe).
EUROPE_ICAO_TO_SUBREG: dict[str, str] = {
    # UK & Ireland
    "EGAA": "Europe-UK", "EGNX": "Europe-UK", "EGPF": "Europe-UK",
    "EGPH": "Europe-UK", "EIDW": "Europe-UK", "EINN": "Europe-UK",
    # North Europe (Scandinavia / Baltic)
    "EKCH": "Europe-North", "ENGM": "Europe-North", "ESSA": "Europe-North",
    # Central Europe
    "EDDH": "Europe-Central", "EDDK": "Europe-Central", "EDDP": "Europe-Central",
    "EPWA": "Europe-Central", "LOWW": "Europe-Central",
    # South Europe
    "LFBO": "Europe-South", "LGAV": "Europe-South", "LICJ": "Europe-South",
    "LIRF": "Europe-South", "LPPT": "Europe-South",
    "LTBJ": "Europe-South", "LTFJ": "Europe-South",
}


# ── Context builder ───────────────────────────────────────────────────────────

def build_context(gc: GraphClient, dt: datetime) -> tuple[str, dict]:
    """
    Returns (context_text, airport_index).
    airport_index: icao → {lat, lon, region, node_role, ...}

    Uses OPTIONAL MATCH so airports with zero jobs are always visible —
    unlike get_pool_health() which only returns airports that have jobs.
    """
    # All airports + their current open job count (0 if none)
    rows = gc.query(
        "MATCH (ap:Airport) "
        "OPTIONAL MATCH (ap)<-[:ORIGINATES_AT]-(cj:CargoJob {status:'AVAILABLE'}) "
        "RETURN ap.icao AS icao, ap.name AS name, ap.region AS region, "
        "ap.node_role AS node_role, ap.cargo_demand_index AS cargo_demand_index, "
        "ap.typical_cargo_types AS typical_cargo_types, "
        "ap.lat AS lat, ap.lon AS lon, count(cj) AS open_jobs "
        "ORDER BY ap.region, ap.icao"
    )
    ap_index = {r["icao"]: dict(r) for r in rows}

    aircraft = gc.query(
        "MATCH (ac:Aircraft {status:'active'})-[:STATIONED_AT]->(ap:Airport) "
        "RETURN ap.icao AS station, ac.airframe_icao AS airframe, "
        "ac.range_nm AS range_nm, ac.max_cargo_weight_kg AS max_kg "
        "ORDER BY ap.icao"
    )
    stationed: dict[str, list] = {}
    for ac in aircraft:
        stationed.setdefault(ac["station"], []).append(
            f"{ac['airframe']}({ac['range_nm']}nm/{ac['max_kg']}kg)"
        )

    routes = gc.query(
        "MATCH (o:Airport)-[:CONNECTS]->(d:Airport) "
        "RETURN o.icao AS frm, d.icao AS to ORDER BY o.region, o.icao"
    )
    routes_by_region: dict[str, set] = {}
    for r in routes:
        reg = ap_index.get(r["frm"], {}).get("region", "?")
        routes_by_region.setdefault(reg, set()).add(f"{r['frm']}→{r['to']}")

    # ── Assemble context text ─────────────────────────────────────────────────
    lines = [
        "=== CURRENT TIME ===",
        dt.strftime('%A %Y-%m-%d %H:%M UTC'),
        "",
        "=== CURRENT JOB POOL — ALL STATIONS ===",
    ]

    for icao, ap in sorted(ap_index.items(), key=lambda x: (x[1].get("region",""), x[0])):
        role   = ap.get("node_role", "?")
        open_j = ap.get("open_jobs", 0)
        idx    = ap.get("cargo_demand_index", 0)
        types  = ap.get("typical_cargo_types") or "mail_postal"
        ac     = ", ".join(stationed.get(icao, ["-"]))
        lines.append(
            f"  {icao} [{ap.get('region','?')}/{role}] demand:{idx}  "
            f"open_jobs:{open_j}  types:[{types}]  aircraft:[{ac}]"
        )

    lines += ["", "=== VALID ROUTES BY REGION (CONNECTS edges) ==="]
    for reg, rset in sorted(routes_by_region.items()):
        if reg == "Oceania":
            continue   # NZ handled separately below
        lines.append(f"  {reg}: {', '.join(sorted(rset))}")

    lines += [
        "",
        "=== NZ NETWORK — STRICT ROUTING ONLY ===",
        "  Tier 2 RJ100 (max 12600kg, all cargo types): NZAA↔NZWN, NZWN↔NZCH, NZCH↔NZQN",
        "  Tier 3a C208F (max 1600kg, all cargo types): NZAA→NZWR, NZAA→NZRO, NZAA→NZGS (+ reverse)",
        "  Tier 3b Kodiak (max 300kg, all cargo types): NZQN→NZTL/NZMF/NZMI, NZCH→NZWS (+ reverse)",
        "  ⚠ No route is valid in NZ unless listed above. Do not invent NZ routes.",
    ]

    return "\n".join(lines), ap_index


# ── MCP-based context builder ─────────────────────────────────────────────────

def build_context_from_mcp(
    airports: list[dict],
    routes:   list[dict],
    aircraft: list[dict],
    dt:       datetime,
) -> tuple[str, dict]:
    """
    Build the same context block as build_context() but from MCP tool data.

    Args:
        airports: list returned by query_airports() MCP tool
        routes:   list returned by query_routes() MCP tool
        aircraft: list returned by query_aircraft() MCP tool
        dt:       current datetime

    Returns (context_text, airport_index) — same shape as build_context().
    """
    ap_index: dict = {ap["icao"]: ap for ap in airports}

    stationed: dict[str, list] = {}
    for ac in aircraft:
        stationed.setdefault(ac["station"], []).append(
            f"{ac['airframe']}({ac['range_nm']}nm/{ac['max_kg']}kg)"
        )

    # Build routes_by_region; split European routes into sub-regions so each
    # Claude call receives a small, focused route list.
    routes_by_region: dict[str, set] = {}
    for r in routes:
        frm = r["frm"]
        reg = ap_index.get(frm, {}).get("region", "?")
        if reg == "Europe":
            key = EUROPE_ICAO_TO_SUBREG.get(frm, "Europe-Other")
        elif reg == "Oceania":
            continue   # NZ handled via NZ NETWORK block
        else:
            key = reg
        routes_by_region.setdefault(key, set()).add(f"{frm}→{r['to']}")

    lines = [
        "=== CURRENT TIME ===",
        dt.strftime("%A %Y-%m-%d %H:%M UTC"),
        "",
        "=== CURRENT JOB POOL — ALL STATIONS ===",
    ]
    for icao, ap in sorted(ap_index.items(), key=lambda x: (x[1].get("region", ""), x[0])):
        role  = ap.get("node_role", "?")
        open_j = ap.get("open_jobs", 0)
        idx   = ap.get("cargo_demand_index", 0)
        types = ap.get("typical_cargo_types") or "mail_postal"
        ac    = ", ".join(stationed.get(icao, ["-"]))
        lines.append(
            f"  {icao} [{ap.get('region','?')}/{role}] demand:{idx}  "
            f"open_jobs:{open_j}  types:[{types}]  aircraft:[{ac}]"
        )

    lines += ["", "=== VALID ROUTES BY REGION (CONNECTS edges) ==="]
    for reg, rset in sorted(routes_by_region.items()):
        lines.append(f"  {reg}: {', '.join(sorted(rset))}")

    lines += [
        "",
        "=== NZ NETWORK — STRICT ROUTING ONLY ===",
        "  Tier 2 RJ100 (max 12600kg, all cargo types): NZAA↔NZWN, NZWN↔NZCH, NZCH↔NZQN",
        "  Tier 3a C208F (max 1600kg, all cargo types): NZAA→NZWR, NZAA→NZRO, NZAA→NZGS (+ reverse)",
        "  Tier 3b Kodiak (max 300kg, all cargo types): NZQN→NZTL/NZMF/NZMI, NZCH→NZWS (+ reverse)",
        "  ⚠ No route is valid in NZ unless listed above. Do not invent NZ routes.",
    ]

    return "\n".join(lines), ap_index


# ── Region splitter ──────────────────────────────────────────────────────────

def _split_by_region(full_context: str) -> dict[str, str]:
    """Split the full context block into one entry per region.

    Fixes a previous bug where the VALID ROUTES section lines were all
    appended to the last-seen region (Oceania) because the parser used a
    single `current` pointer that was never reset for the routes section.
    Now each "  RegionName: ..." route line is sent to the matching region.
    """
    import re

    regions: dict[str, list[str]] = {}
    current: str | None = None
    header_lines: list[str] = []
    in_header = True
    nz_block: list[str] = []
    in_nz = False
    in_routes = False

    for line in full_context.splitlines():
        # ── NZ NETWORK block — capture verbatim for Oceania ──────────────────
        if line.startswith("=== NZ NETWORK"):
            in_nz = True
            in_routes = False
        if in_nz:
            nz_block.append(line)
            continue

        # ── VALID ROUTES section header ───────────────────────────────────────
        if "=== VALID ROUTES BY REGION" in line:
            in_routes = True
            # Broadcast the section header to every region already known
            for reg_lines in regions.values():
                reg_lines.append("")
                reg_lines.append(line)
            continue

        # ── Route lines: "  RegionName: route1, route2, …" ───────────────────
        if in_routes:
            if line.strip() == "":          # blank line ends the section
                in_routes = False
                continue
            # Matches "  Europe-UK: ...", "  Asia: ...", "  North America: ..." etc.
            m = re.match(r"  ([A-Za-z][A-Za-z -]+): (.+)", line)
            if m:
                route_region = m.group(1).strip()
                if route_region in regions:
                    regions[route_region].append(line)
            continue                        # never treat as an airport line

        # ── Section headers before any airport lines → go into shared header ─
        if in_header and not line.startswith("  "):
            header_lines.append(line)
            continue

        in_header = False

        # ── Airport line: "  ICAO [Region/role] …" ───────────────────────────
        m = re.match(r"  ([A-Z]{4}) \[([^/]+)/", line)
        if m:
            icao       = m.group(1)
            raw_region = m.group(2)
            # European airports are split into sub-regions to keep context small
            if raw_region == "Europe":
                current = EUROPE_ICAO_TO_SUBREG.get(icao, "Europe-Other")
            else:
                current = raw_region
            regions.setdefault(current, list(header_lines))
        if current:
            regions[current].append(line)

    # ── Append NZ block to Oceania; remind others to stay intra-regional ─────
    nz_str = "\n".join(nz_block)
    for region, lines in regions.items():
        if region == "Oceania":
            lines.append(nz_str)
        else:
            lines.append("\nReminder: Only intra-regional routes are valid.")

    return {region: "\n".join(lines) for region, lines in regions.items()}


# ── Job proposal validator ────────────────────────────────────────────────────

def validate_job(job: dict, ap_index: dict) -> tuple[bool, str]:
    """
    Returns (valid, reason).
    Checks: airports known, same region, cargo type valid, NZ routing rules.
    """
    o = job.get("origin_icao", "")
    d = job.get("dest_icao", "")
    c = job.get("cargo_type", "")

    if o not in ap_index:
        return False, f"Unknown origin: {o}"
    if d not in ap_index:
        return False, f"Unknown dest: {d}"
    if o == d:
        return False, "Origin equals destination"
    if c not in VALID_CARGO_TYPES:
        return False, f"Invalid cargo type: {c}"

    o_region = ap_index[o]["region"]
    d_region = ap_index[d]["region"]
    if o_region != d_region:
        return False, f"Cross-region: {o}({o_region}) → {d}({d_region})"

    # NZ strict routing
    if o in NZ_AIRPORT_ICAOS or d in NZ_AIRPORT_ICAOS:
        allowed = [r["icao"] for r in NZ_ROUTE_MAP.get(o, [])]
        if d not in allowed:
            return False, f"NZ routing violation: {o}→{d} not in route map"
        # cargo type must match NZ rule
        for r in NZ_ROUTE_MAP.get(o, []):
            if r["icao"] == d and r.get("cargo_override"):
                if c != r["cargo_override"]:
                    return False, f"NZ cargo mismatch: {o}→{d} must be {r['cargo_override']}"
                break

    return True, "ok"
