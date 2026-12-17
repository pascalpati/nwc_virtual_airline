"""
flight_agent_handler.py — AWS Lambda handler for the LLM-driven flight planning agent.

Triggered by EventBridge every 6 hours, 10 minutes after the cargo agent
so the job pool is fully populated before planning begins.

Requires env var:
    MCP_URL — e.g. http://<ec2-public-ip>:8000/mcp

Flow:
    EventBridge → Lambda → FlightPlanningAgent → DeepSeek (Bedrock) → MCP (EC2) → Neo4j
"""
import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

log = logging.getLogger()
log.setLevel(logging.INFO)


def handler(event, context):
    """Lambda entry point — runs the LLM-driven FlightPlanningAgent."""
    mcp_url = os.environ.get("MCP_URL", "")
    if not mcp_url:
        msg = "MCP_URL environment variable is not set"
        log.error(msg)
        return {"statusCode": 500, "body": json.dumps({"error": msg})}

    from src.knowledge_graph.graph_client import GraphClient
    from src.agents.flight_planning_agent import FlightPlanningAgent

    # EventBridge payload: { "detail": { "region": "Europe" } }
    region = (event.get("detail") or {}).get("region") or None
    if region:
        log.info("Region filter: %s", region)

    dt = datetime.now(timezone.utc)
    log.info("FlightPlanningAgent starting — %s  mcp=%s", dt.isoformat(), mcp_url)

    gc = GraphClient.get()
    try:
        agent  = FlightPlanningAgent(mcp_url=mcp_url)
        result = agent.run(gc, dt=dt, region=region)

        log.info(
            "Agent complete — action=%s flights_created=%s",
            result.get("action"),
            result.get("flights_created"),
        )
        return {"statusCode": 200, "body": json.dumps(result, default=str)}

    except Exception as exc:
        log.exception("FlightPlanningAgent failed: %s", exc)
        return {"statusCode": 500, "body": json.dumps({"error": str(exc)})}
    finally:
        gc.close()
