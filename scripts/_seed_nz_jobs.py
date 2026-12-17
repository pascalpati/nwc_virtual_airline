"""
Directly seed a representative set of NZ cargo jobs via the MCP tool
so the FlightPlanningAgent has real NZ demand to work with.
Uses varied cargo types now that all NZ airports have cargo_terminal=true.
"""
import sys, json, uuid
sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()
from src.mcp.client import MCPToolClient

RUN_ID = str(uuid.uuid4())

# (origin, dest, cargo_type)
JOBS = [
    # RJ100 trunk routes — heavier, higher-value types
    ("NZAA",  "NZWN",  "express_courier"),
    ("NZAA",  "NZWN",  "general_freight"),
    ("NZWN",  "NZCH",  "perishables"),
    ("NZWN",  "NZCH",  "general_freight"),
    ("NZCH",  "NZQN",  "express_courier"),
    ("NZCH",  "NZQN",  "perishables"),
    ("NZQN",  "NZCH",  "general_freight"),
    # C208F North Island feeder — mixed types
    ("NZAA",  "NZWR",  "express_courier"),
    ("NZWR",  "NZAA",  "general_freight"),
    ("NZAA",  "NZRO",  "general_freight"),
    ("NZRO",  "NZAA",  "express_courier"),
    ("NZAA",  "NZGS",  "general_freight"),
    ("NZGS",  "NZAA",  "express_courier"),
    # Kodiak South Island STOL — small but varied
    ("NZQN",  "NZTL",  "general_freight"),
    ("NZTL",  "NZQN",  "express_courier"),
    ("NZQN",  "NZMF",  "mail_postal"),
    ("NZMF",  "NZQN",  "general_freight"),
    ("NZCH",  "NZWS",  "general_freight"),
    ("NZWS",  "NZCH",  "express_courier"),
]

client = MCPToolClient()
ok, fail = 0, 0
for origin, dest, ctype in JOBS:
    result = client.call_tool("generate_cargo_job", {
        "origin_icao": origin,
        "dest_icao":   dest,
        "cargo_type":  ctype,
        "run_id":      RUN_ID,
    })
    data = json.loads(result) if isinstance(result, str) else result
    if data.get("success"):
        print(f"  ✓ {origin}→{dest}  {ctype:<20}  {data.get('weight_kg', 0):.0f}kg  ${data.get('revenue_usd', 0):.0f}")
        ok += 1
    else:
        print(f"  ✗ {origin}→{dest}  {ctype}  ERROR: {data.get('error')}")
        fail += 1

print(f"\n{ok} jobs created, {fail} failed.")
