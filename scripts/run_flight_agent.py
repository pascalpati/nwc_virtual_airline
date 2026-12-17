"""
run_flight_agent.py — Run the FlightPlanningAgent.

Reads AVAILABLE cargo jobs from the graph, assigns aircraft, and creates
Flight nodes with DEPARTS_FROM, ARRIVES_AT, OPERATED_BY, and CARRIES edges.

Run cargo jobs first if the pool is empty:
    python scripts/run_cargo_agent.py

Usage:
    python scripts/run_flight_agent.py
    python scripts/run_flight_agent.py --mcp http://my-ec2:8000/mcp
"""
import sys, logging
sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")

from src.knowledge_graph.graph_client import GraphClient
from src.agents.flight_planning_agent import FlightPlanningAgent

MCP_DEFAULT = "http://localhost:8000/mcp"

def main() -> None:
    mcp_url = MCP_DEFAULT
    for i, arg in enumerate(sys.argv[1:]):
        if arg == "--mcp" and i + 2 < len(sys.argv):
            mcp_url = sys.argv[i + 2]

    print("\n✈  NWC FlightPlanningAgent")
    print(f"   MCP server : {mcp_url}")
    print("=" * 55)

    gc     = GraphClient.get()
    agent  = FlightPlanningAgent(mcp_url=mcp_url)
    result = agent.run(gc)

    print(f"\n{'─'*55}")
    print(f"  run_id         : {result['run_id']}")
    print(f"  flights created: {result.get('flights_created', 0)}")
    print(f"  cycle time ms  : {result.get('cycle_ms', 0)}")

    rejected = result.get("rejected", [])
    if rejected:
        print(f"\n  ⚠ Rejected proposals ({len(rejected)}):")
        for r in rejected:
            print(f"     {r.get('origin_icao')}→{r.get('dest_icao')} "
                  f"[{r.get('aircraft_name')}]: {r.get('reject_reason')}")

    print(f"\n  To verify flights in the graph:")
    print(f"  MATCH (f:Flight) RETURN f.flight_number, f.status, "
          f"f.origin_icao, f.destination_icao, f.aircraft_name")
    print()

    gc.close()

if __name__ == "__main__":
    main()
