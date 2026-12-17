"""
cargo_cycle_handler.py — AWS Lambda handler for the NWC 3-day cargo cycle.

Triggered by EventBridge Scheduler every 3 days (rate(3 days)).
Calls run_cycle() directly (no MCP server required).
"""
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

# Lambda extracts zip to /var/task — ensure src/ is importable
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

log = logging.getLogger()
log.setLevel(logging.INFO)


def handler(event, context):
    """Lambda entry point — runs one cargo generation cycle."""
    from src.knowledge_graph.graph_client import GraphClient
    from src.tools.cargo_job_tool import run_cycle

    dt = datetime.now(timezone.utc)
    log.info("Cargo cycle starting — %s", dt.isoformat())

    gc = GraphClient.get()
    try:
        summary = run_cycle(gc, dt=dt)
        log.info(
            "Cycle complete — jobs_created=%s expired=%s surges=%s",
            summary.get("jobs_created"),
            summary.get("expired"),
            summary.get("surges"),
        )
        return {"statusCode": 200, "body": json.dumps(summary, default=str)}
    except Exception as exc:
        log.exception("Cargo cycle failed: %s", exc)
        return {"statusCode": 500, "body": json.dumps({"error": str(exc)})}
    finally:
        gc.close()
