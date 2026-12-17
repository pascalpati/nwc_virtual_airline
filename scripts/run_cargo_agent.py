"""
run_cargo_agent.py — Run the CargoJobAgent.

Intended to be called once per day by the OrchestratorAgent.
Can also be run manually for testing.

Usage:
    python scripts/run_cargo_agent.py
    python scripts/run_cargo_agent.py --mcp http://my-ec2:8000/mcp
"""

import sys, logging
sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")

from src.knowledge_graph.graph_client import GraphClient
from src.agents.cargo_job_agent import CargoJobAgent

MCP_DEFAULT = "http://localhost:8000/mcp"

def main() -> None:
    mcp_url = MCP_DEFAULT
    for i, arg in enumerate(sys.argv[1:]):
        if arg == "--mcp" and i + 2 < len(sys.argv):
            mcp_url = sys.argv[i + 2]

    print("\n🤖 NWC CargoJobAgent")
    print(f"   MCP server : {mcp_url}")
    print("=" * 55)

    gc     = GraphClient.get()
    agent  = CargoJobAgent(mcp_url=mcp_url)
    result = agent.run(gc)
    gc.close()

    action = result.get("action", "RUN_CYCLE")

    print(f"\n✅  Action    : {result.get('action')}")
    print(f"    Reasoning : {result.get('reasoning')}")

    obs = result.get("observations", [])
    if obs:
        print("   Observations:")
        for o in obs:
            print(f"     • {o}")

    print(f"\n{'─' * 55}")
    print(f"  run_id        : {result.get('run_id')}")
    print(f"  jobs created  : {result.get('jobs_created')}")
    print(f"  expired       : {result.get('expired')}")
    print(f"  cycle time ms : {result.get('cycle_ms')}")

    rejected = result.get("rejected", [])
    if rejected:
        print(f"\n  ⚠ Rejected proposals ({len(rejected)}):")
        for r in rejected:
            print(f"     {r.get('origin_icao')}→{r.get('dest_icao')} "
                  f"[{r.get('cargo_type')}]: {r.get('reject_reason')}")

    print(f"\n  To compare runs:")
    print(f"  python scripts/compare_runs.py")
    print(f"  python scripts/compare_runs.py <run_id_a> {result.get('run_id')}\n")


if __name__ == "__main__":
    main()
