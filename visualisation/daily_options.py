"""daily_options.py — how the dispatch board looks day to day.

economy_sim.py checks the year-end result; this checks what a player sees
each session: how many of the board's options make money. It plays new
companies with a simulated player (who flies, so cargo is used up) and on
every day counts the profitable single runs and charters an aircraft can fly
from where it stands, and the runs that still pay after bringing one there.

    python visualisation/daily_options.py                 # 5 companies x 30 days
    python visualisation/daily_options.py --seeds 8 --days 40 --player planner

Target (2026-12-20): on most days a few green options, rarely none.
"""
from __future__ import annotations

import argparse
import statistics as st
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.economy.dispatch import remote_runs, session_options  # noqa: E402
from src.economy.engine import Economy, World, load_params  # noqa: E402
from src.economy.policies import POLICIES  # noqa: E402


def run(params: dict, world: World, seed: int, days: int, player: str) -> list[dict]:
    e = Economy(params, world, seed)
    out = []
    for _ in range(days):
        e.start_day()
        if e.bankrupt_day:
            break
        ds = [d for _, d in session_options(e)]
        away = [d["position"]["profit"] for _, d in remote_runs(e) if d["position"]]
        green = [d["profit"] for d in ds if d["profit"] > 0]
        out.append({"day": e.day, "options": len(ds), "green": len(green),
                    "away": sum(p > 0 for p in away), "best": max([d["profit"] for d in ds] + away, default=0)})
        m = POLICIES[player](e)
        res = e.fly(m) if m else None
        e.end_day(res, m)
    return out


def summary(days: list[dict]) -> dict:
    g = [d["green"] for d in days]
    return {"days": len(days), "green_median": st.median(g),
            "zero_pct": 100 * sum(x == 0 for x in g) / len(g),
            "two_plus_pct": 100 * sum(x >= 2 for x in g) / len(g),
            "away_median": st.median(d["away"] for d in days),
            "nothing_pct": 100 * sum(not d["green"] and not d["away"] for d in days) / len(days),
            "best_median": st.median(d["best"] for d in days)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--player", default="smart", choices=sorted(POLICIES))
    ap.add_argument("--verbose", action="store_true", help="print every day")
    args = ap.parse_args()
    params, world = load_params(), World()
    t0, all_days = time.time(), []
    for seed in range(args.seeds):
        days = run(params, world, seed, args.days, args.player)
        all_days += days
        if args.verbose:
            print(f"seed {seed}: " + " ".join(str(d["green"]) for d in days))
    s = summary(all_days)
    print(f"{s['days']} days ({args.seeds} companies, player {args.player}): green options per day "
          f"median {s['green_median']}, days with none {s['zero_pct']:.0f} %, days with 2+ "
          f"{s['two_plus_pct']:.0f} %; paying after positioning median {s['away_median']}; days with neither "
          f"{s['nothing_pct']:.0f} %; best option median ${s['best_median']:,.0f}  [{time.time() - t0:.0f} s]")


if __name__ == "__main__":
    main()
