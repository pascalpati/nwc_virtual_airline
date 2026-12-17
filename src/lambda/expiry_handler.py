"""
expiry_handler.py — AWS Lambda handler for daily cargo job expiry.

Triggered by EventBridge Scheduler daily at 00:00 UTC.
Expires stale jobs and purges old ones older than 3 days.
"""
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

log = logging.getLogger()
log.setLevel(logging.INFO)


def handler(event, context):
    """Lambda entry point — expires stale cargo jobs."""
    from src.knowledge_graph.graph_client import GraphClient
    from src.tools.cargo_job_tool import expire_stale_jobs, purge_old_jobs

    log.info("Job expiry starting")

    gc = GraphClient.get()
    try:
        expired = expire_stale_jobs(gc)
        purged  = purge_old_jobs(gc, retain_days=3)
        log.info("Expiry complete — expired=%s purged=%s", expired, purged)
        return {
            "statusCode": 200,
            "body": json.dumps({"expired": expired, "purged": purged}),
        }
    except Exception as exc:
        log.exception("Expiry job failed: %s", exc)
        return {"statusCode": 500, "body": json.dumps({"error": str(exc)})}
    finally:
        gc.close()
