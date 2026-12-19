"""placement_study.py — where should the pool aircraft start? (todo 12/13)

Under the single-aircraft economy only one aircraft flies per session, so a
fleet placement is worth the best mission available from ANY parked
aircraft that day. Two aircraft at the same airport add little; aircraft
spread over the airports where each type earns most add a lot.

1. Simulate company days of cargo and charter offers (no flying) over
   several seeds.
2. For every type and airport, record the best mission an aircraft of that
   type parked there could fly that day (1–2 cargo legs, or a charter).
3. Greedy placement: add aircraft one at a time (within each type's count)
   where it raises the average daily best the most.
4. Also report the marginal value of one extra aircraft of each type.

    python visualisation/placement_study.py              # current fleet counts
    python visualisation/placement_study.py --days 40 --seeds 6
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.economy.engine import Airframe, Economy, World, load_params  # noqa: E402
from src.economy.policies import _cargo_options, _charter_options  # noqa: E402

OUT = Path(__file__).resolve().parent / "output" / "placement_study.json"
TYPES = ("B772F", "MD11F", "B738F", "RJ1HQT")


def sample_values(world: World, params: dict, days: int, seeds: int, warmup: int = 3) -> dict:
    """values[(type, icao)] = list of best-mission profit per sampled day (−inf if none)."""
    origins = {t: sorted({o for (o, d) in world.pairs if world.allowed(t, o, d)}) for t in TYPES}
    for ch in params["charters"]["offers"].values():           # charter starts count too
        for a, b in ch["round_trips"]:
            for t in TYPES:
                if a not in origins[t]:
                    origins[t].append(a)
    values: dict = collections.defaultdict(list)
    for seed in range(seeds):
        e = Economy(params, world, seed=1000 + seed)
        for day in range(warmup + days):
            e.start_day()
            if day < warmup:
                continue
            for t in TYPES:
                spec = world.spec_by_code[t]
                for x in origins[t]:
                    ghost = Airframe(f"ghost {t}", t, spec, x)
                    best = float("-inf")
                    charters = [m for m in _charter_options(e, ghost, 2)     # count each offer once,
                                if m.legs[0].o == x and m.charter["offered_day"] == e.day]   # on its first day
                    for m in _cargo_options(e, ghost, 2, allow_ferry=False) + charters:
                        res = e.evaluate(m)
                        if res and res.profit > best:
                            best = res.profit
                    values[(t, x)].append(best)
    return values


def daily_best(placement: list[tuple[str, str]], values: dict, n: int) -> list[float]:
    out = [0.0] * n                     # 0 = do nothing (skip) if nothing pays
    for key in placement:
        for i, v in enumerate(values[key]):
            if v > out[i]:
                out[i] = v
    return out


def greedy(values: dict, quota: dict, n: int, start: list | None = None) -> list[tuple[str, str, float]]:
    """Add aircraft where they raise the average daily best most. When nothing adds value any
    more (common for the 777F), spread the rest over the best airports not yet holding the type."""
    placed = list(start or [])
    alone = {k: sum(max(v, 0) for v in vals) / n for k, vals in values.items()}
    cur = daily_best(placed, values, n)
    steps = []
    left = dict(quota)
    while any(left.values()):
        best = None
        for key, vals in values.items():
            if not left.get(key[0]):
                continue
            gain = sum(max(v, c) - c for v, c in zip(vals, cur)) / n
            score = gain + (0.02 * alone[key] if key not in placed else 0)
            if best is None or score > best[2]:
                best = (key, gain, score)
        if best is None:
            break
        key, gain, _ = best
        placed.append(key)
        left[key[0]] -= 1
        cur = [max(v, c) for v, c in zip(values[key], cur)]
        steps.append((key[0], key[1], gain))
    return steps


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--extra", type=int, default=3, help="extra aircraft of each type to test")
    args = ap.parse_args()

    world, params = World(), load_params()
    counts = collections.Counter(a["newsky_code"] for a in world.fleet)
    values = sample_values(world, params, args.days, args.seeds)
    n = args.days * args.seeds

    current = [(a["newsky_code"], a["station_icao"]) for a in world.fleet]
    for key in current:
        values.setdefault(key, [float("-inf")] * n)
    cur_avg = sum(daily_best(current, values, n)) / n

    steps = greedy(values, dict(counts), n)
    opt = [(t, x) for t, x, _ in steps]
    opt_avg = sum(daily_best(opt, values, n)) / n

    print(f"Sampled {n} company days ({args.seeds} seeds × {args.days} days).")
    print(f"Average best mission per session: current positions ${cur_avg:,.0f}, optimised ${opt_avg:,.0f}\n")
    print("Optimised start positions (in order of value added):")
    for t, x, g in steps:
        print(f"  {t:<7} {x}  +${g:,.0f}/session")

    print("\nStand-alone value of each airport per type (avg best mission, share of days it pays):")
    table = {}
    for t in TYPES:
        rows = []
        for (tt, x), vals in values.items():
            if tt != t:
                continue
            pos = [v for v in vals if v > 0]
            rows.append((x, sum(max(v, 0) for v in vals) / n, len(pos) / n))
        rows.sort(key=lambda r: r[1], reverse=True)
        table[t] = rows
        print(f"  {t}: " + ", ".join(f"{x} ${v:,.0f} ({p:.0%})" for x, v, p in rows[:8]))

    extra = {}
    for t in TYPES:
        more = greedy(values, {t: args.extra}, n, start=opt)
        extra[t] = [(x, round(g)) for _, x, g in more]
    print("\nValue of extra aircraft on top of the optimised fleet:")
    for t, xs in extra.items():
        print(f"  {t}: " + ", ".join(f"+1 at {x} +${g:,}/session" for x, g in xs))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "days": n, "current_avg": round(cur_avg), "optimised_avg": round(opt_avg),
        "optimised": [{"type": t, "icao": x, "gain": round(g)} for t, x, g in steps],
        "airport_value": {t: [{"icao": x, "avg": round(v), "pays_pct": round(100 * p)} for x, v, p in rows]
                          for t, rows in table.items()},
        "extra": extra,
    }, indent=1), encoding="utf-8")
    print(f"\nWrote {OUT}")


if __name__ == "__main__":
    main()
