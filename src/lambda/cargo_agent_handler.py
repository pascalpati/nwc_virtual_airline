"""
cargo_agent_handler.py — AWS Lambda handler for the LLM-driven cargo agent.

Triggered by EventBridge every 6 hours (same schedule as cargo_cycle_handler,
but uses CargoJobAgent + DeepSeek via Bedrock + MCP server on EC2).

Requires env var:
    MCP_URL — e.g. http://<ec2-public-ip>:8000/mcp

Flow:
    EventBridge → Lambda → CargoJobAgent → DeepSeek (Bedrock) → MCP (EC2) → Neo4j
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
    """Lambda entry point — runs the LLM-driven CargoJobAgent."""
    mcp_url = os.environ.get("MCP_URL", "")
    if not mcp_url:
        msg = "MCP_URL environment variable is not set"
        log.error(msg)
        return {"statusCode": 500, "body": json.dumps({"error": msg})}

    from src.knowledge_graph.graph_client import GraphClient
    from src.agents.cargo_job_agent import CargoJobAgent

    # EventBridge payload puts custom fields in "detail".
    # Supported: { "detail": { "region": "Europe" } }
    region = (event.get("detail") or {}).get("region") or None
    if region:
        log.info("Region filter: %s", region)

    dt = datetime.now(timezone.utc)
    log.info("CargoJobAgent starting — %s  mcp=%s", dt.isoformat(), mcp_url)

    gc = GraphClient.get()
    try:
        agent  = CargoJobAgent(mcp_url=mcp_url)
        result = agent.run(gc, dt=dt, region=region)

        log.info(
            "Agent complete — action=%s jobs_created=%s expired=%s",
            result.get("action"),
            result.get("jobs_created"),
            result.get("expired"),
        )
        return {"statusCode": 200, "body": json.dumps(result, default=str)}

    except Exception as exc:
        log.exception("CargoJobAgent failed: %s", exc)
        return {"statusCode": 500, "body": json.dumps({"error": str(exc)})}
    finally:
        gc.close()
