"""
run_cargo_cycle.py — Run one 3-day cargo generation cycle against live AuraDB.

Usage:
    python scripts/run_cargo_cycle.py                     # current UTC time
    python scripts/run_cargo_cycle.py --dt 2024-12-20T10:00:00  # simulate Christmas peak
    python scripts/run_cargo_cycle.py --dt 2024-11-29T14:00:00  # simulate Black Friday

The script prints a full pool-health table after the cycle completes.
"""

from __future__ import annotations
import argparse
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")

from src.knowledge_graph.graph_client import GraphClient
from src.tools.cargo_job_tool import run_cycle, MINIMUM_POOL_SIZE


def _parse_dt(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _print_health(health: dict, unhealthy: list[str]) -> None:
    print(f"\n{'ICAO':<8} {'Open':>6} {'Min':>5} {'Status'}")
    print("-" * 30)
    for icao in sorted(health):
        v = health[icao]
        status = "✅ OK" if v["healthy"] else "⚠️  LOW"
        print(f"{icao:<8} {v['open_jobs']:>6} {v['minimum']:>5}  {status}")

    if unhealthy:
        print(f"\n⚠️  Unhealthy airports: {', '.join(unhealthy)}")
    else:
        print("\n✅ All stations above minimum pool threshold.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one NWC cargo generation cycle.")
    parser.add_argument(
        "--dt",
        default=None,
        help="Simulate a specific UTC datetime (ISO format, e.g. 2024-12-20T10:00:00)",
    )
    args = parser.parse_args()
    dt = _parse_dt(args.dt)

    print(f"\n🚀 NWC Cargo Cycle  —  {dt.strftime('%A %d %b %Y %H:%M UTC')}")
    print("=" * 55)

    gc = GraphClient.get()
    summary = run_cycle(gc, dt=dt)
    gc.close()

    print(f"\n{'─'*55}")
    print(f"  Jobs created  : {summary['jobs_created']}")
    print(f"  Surge events  : {summary['surges']}")
    print(f"  Jobs expired  : {summary['expired']}")
    print(f"  Cycle time    : {summary['cycle_at']}")

    _print_health(summary["pool_health"], summary["unhealthy_airports"])


if __name__ == "__main__":
    main()
