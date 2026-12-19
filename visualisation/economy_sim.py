"""economy_sim.py — stress-test the NWC company economy (docs/economy_design.md).

Plays the economy with several simulated players (src/economy/policies.py)
across market scenarios and many random seeds, then writes an HTML report to
visualisation/output/economy_sim.html and prints a summary table.

    python visualisation/economy_sim.py                    # 1 year, 3 sessions/week
    python visualisation/economy_sim.py --sessions 312 --seeds 30 --open

Rerun it after changing data/economy.json to see whether the economy still
puts the right pressure on: careful play earns a modest margin, careless play
or a long slump with thin cash goes bankrupt.
"""
from __future__ import annotations

import argparse
import copy
import json
import statistics as st
import sys
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.economy.engine import Economy, World, load_params  # noqa: E402
from src.economy.policies import POLICIES  # noqa: E402

OUT = Path(__file__).resolve().parent / "output" / "economy_sim.html"

SCENARIOS = {
    "normal": {},
    "slump":  {"index_mean": 0.80, "index_start": 0.85},   # like 2023
    "boom":   {"index_mean": 1.20, "index_start": 1.10},   # like 2021
}
POLICY_ORDER = ["smart", "casual", "planner", "favourite", "smart_1", "widebody", "careless"]


def play(params: dict, world: World, policy: str, seed: int, sessions: int) -> Economy:
    e = Economy(params, world, seed)
    for _ in range(sessions):
        e.start_day()
        if e.bankrupt_day:
            break
        m = POLICIES[policy](e)
        res = e.fly(m) if m else None
        e.end_day(res, m)
    return e


def summarise(runs: list[Economy], capital: float) -> dict:
    nets = [e.equity - capital for e in runs]
    revs = [e.totals["revenue"] for e in runs]
    margins = [n / r * 100 for n, r in zip(nets, revs) if r]
    t = {k: st.median(e.totals[k] for e in runs) for k in runs[0].totals}
    c = {k: st.median(e.counts[k] for e in runs) for k in runs[0].counts}
    lf = [e.totals["payload_kg"] / e.totals["capacity_kg"] * 100 for e in runs if e.totals["capacity_kg"]]
    return {
        "bankrupt": sum(e.bankrupt_day is not None for e in runs), "runs": len(runs),
        "net_median": st.median(nets), "net_p10": sorted(nets)[len(nets) // 10],
        "net_p90": sorted(nets)[min(len(nets) - 1, len(nets) * 9 // 10)],
        "margin_median": st.median(margins) if margins else 0,
        "lowest_cash_median": st.median(min(h["cash"] for h in e.history) for e in runs),
        "load_factor": st.median(lf) if lf else 0,
        "reputation": st.median(e.reputation for e in runs),
        "totals": t, "counts": c,
        "equity_paths": [[h["equity"] for h in e.history] for e in runs],
    }


def median_path(paths: list[list[float]], n: int, capital: float) -> list[float]:
    out = []
    for i in range(n):
        vals = [p[i] if i < len(p) else (p[-1] if p else capital) for p in paths]
        out.append(st.median(vals))
    return out


def svg_chart(series: dict[str, list[float]], capital: float, w=760, h=300) -> str:
    colours = {"smart": "#2fb36b", "casual": "#4ea3e0", "planner": "#9acd32", "favourite": "#e0b43a",
               "smart_1": "#b07ce8", "widebody": "#e0544a", "careless": "#8a99a6"}
    allv = [v for s in series.values() for v in s] + [capital, 0]
    lo, hi = min(allv), max(allv)
    n = max(len(s) for s in series.values())
    x = lambda i: 50 + (w - 70) * i / max(n - 1, 1)
    y = lambda v: 15 + (h - 45) * (hi - v) / (hi - lo or 1)
    parts = [f'<svg viewBox="0 0 {w} {h}" width="100%" style="max-width:{w}px">']
    for frac in (0, .25, .5, .75, 1):
        v = lo + (hi - lo) * frac
        parts.append(f'<line x1="50" x2="{w-20}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="#26313a"/>'
                     f'<text x="45" y="{y(v)+4:.1f}" text-anchor="end" fill="#8a99a6" font-size="11">${v/1e6:.1f}M</text>')
    parts.append(f'<line x1="50" x2="{w-20}" y1="{y(0):.1f}" y2="{y(0):.1f}" stroke="#e0544a" stroke-dasharray="4 4"/>')
    parts.append(f'<line x1="50" x2="{w-20}" y1="{y(capital):.1f}" y2="{y(capital):.1f}" stroke="#8a99a6" stroke-dasharray="2 4"/>')
    for name, s in series.items():
        pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(s))
        parts.append(f'<polyline fill="none" stroke="{colours.get(name, "#fff")}" stroke-width="2" points="{pts}"/>')
    parts.append(f'<text x="{w-20}" y="{h-8}" text-anchor="end" fill="#8a99a6" font-size="11">sessions →</text></svg>')
    legend = " ".join(f'<span style="color:{colours.get(k)}">■</span> {k}' for k in series)
    return "".join(parts) + f'<div class="muted">{legend} · dashed red = zero · dotted = starting capital</div>'


def report(results: dict, params: dict, args, sample: Economy, elapsed: float) -> str:
    capital = params["company"]["start_capital_usd"]
    rows = []
    for sc in SCENARIOS:
        for pol in POLICY_ORDER:
            r = results[sc][pol]
            rows.append(f"<tr><td>{sc}</td><td>{pol}</td><td class=n>{r['bankrupt']}/{r['runs']}</td>"
                        f"<td class=n>{r['net_median']/1e6:+.2f}M</td><td class=n>{r['net_p10']/1e6:+.2f} … {r['net_p90']/1e6:+.2f}M</td>"
                        f"<td class=n>{r['margin_median']:+.1f}%</td><td class=n>{r['lowest_cash_median']/1e6:+.2f}M</td>"
                        f"<td class=n>{r['load_factor']:.0f}%</td><td class=n>{r['reputation']:.0f}</td>"
                        f"<td class=n>{r['counts']['charters_flown']:.0f}/{r['counts']['charters_offered']:.0f}</td></tr>")
    charts = "".join(
        f"<h3>{sc}</h3>" + svg_chart({p: median_path(results[sc][p]["equity_paths"], args.sessions, capital)
                                      for p in POLICY_ORDER}, capital)
        for sc in SCENARIOS)
    t = results["normal"]["casual"]["totals"]
    pl = [("Revenue", t["revenue"]), ("Aircraft hire", -t["hire"]), ("Fuel", -t["fuel"]),
          ("Landing, handling, ATC", -t["fees"]), ("Cargo insurance", -t["insurance"]),
          ("Sales commission", -t["commission"]), ("Overhead", -t["overhead"]), ("Interest", -t["interest"])]
    pl_rows = "".join(f"<tr><td>{k}</td><td class=n>{v:,.0f}</td><td class=n>{v/t['revenue']*100:+.1f}%</td></tr>"
                      for k, v in pl)
    net = sum(v for _, v in pl)
    log = "".join(f"<tr><td>{h['day']}</td><td>{h['date']}</td><td>{h['mission'] or '—'}</td><td class=n>{h['profit']:,}</td>"
                  f"<td class=n>{h['cash']:,}</td><td class=n>{h['equity']:,}</td><td class=n>{h['market']}</td>"
                  f"<td class=n>{h['reputation']}</td></tr>" for h in sample.history[:60])
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>NWC economy simulation</title>
<style>body{{background:#0f1418;color:#d8e0e6;font:13px/1.45 system-ui,Segoe UI,sans-serif;max-width:1000px;margin:24px auto;padding:0 16px}}
h1{{font-size:20px}} h2{{font-size:16px;margin-top:28px}} h3{{font-size:13px;color:#8a99a6;margin:14px 0 4px}}
table{{border-collapse:collapse;width:100%}} td,th{{padding:4px 8px;border-bottom:1px solid #26313a;text-align:left}}
th{{color:#8a99a6;font-weight:600}} .n{{text-align:right;font-variant-numeric:tabular-nums}} .muted{{color:#8a99a6}}</style></head><body>
<h1>NWC economy simulation</h1>
<p class="muted">{args.seeds} seeds × {args.sessions} sessions (≈{args.sessions/3:.0f} weeks at 3 sessions a week) per player and scenario.
Starting capital ${capital/1e6:.2f}M, credit line ${params['company']['credit_line_usd']/1e6:.2f}M. Ran in {elapsed:.0f}s.
Parameters: data/economy.json. Rules: docs/economy_design.md.</p>
<h2>Results</h2>
<table><tr><th>Market</th><th>Player</th><th class=n>Bankrupt</th><th class=n>Net (median)</th><th class=n>Net p10 … p90</th>
<th class=n>Margin</th><th class=n>Lowest cash</th><th class=n>Load</th><th class=n>Rep.</th><th class=n>Charters</th></tr>{''.join(rows)}</table>
<h2>Median equity over time</h2>{charts}
<h2>Casual player, normal market — median profit and loss</h2>
<table>{pl_rows}<tr><td><b>Net result</b></td><td class=n><b>{net:,.0f}</b></td><td class=n><b>{net/t['revenue']*100:+.1f}%</b></td></tr></table>
<p class="muted">Block hours {t['block_hours']:.0f} (positioning {t['ferry_hours']:.0f}).</p>
<h2>Sample run — casual player, normal market, seed 0 (first 60 sessions)</h2>
<table><tr><th>Day</th><th>Date</th><th>Flight</th><th class=n>Profit</th><th class=n>Cash</th><th class=n>Equity</th><th class=n>Market</th><th class=n>Rep.</th></tr>{log}</table>
</body></html>"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sessions", type=int, default=156, help="sessions per run (default 156 = a year at 3/week)")
    ap.add_argument("--seeds", type=int, default=20, help="random seeds per player and scenario")
    ap.add_argument("--open", action="store_true", help="open the report in the default browser")
    args = ap.parse_args()

    t0 = time.time()
    world, base = World(), load_params()
    capital = base["company"]["start_capital_usd"]
    results: dict = {}
    for sc, overrides in SCENARIOS.items():
        params = copy.deepcopy(base)
        params["market"].update(overrides)
        results[sc] = {}
        for pol in POLICY_ORDER:
            runs = [play(params, world, pol, seed, args.sessions) for seed in range(args.seeds)]
            results[sc][pol] = summarise(runs, capital)
            r = results[sc][pol]
            print(f"{sc:7} {pol:10} bankrupt {r['bankrupt']:2}/{r['runs']}  net {r['net_median']/1e6:+6.2f}M "
                  f"(p10 {r['net_p10']/1e6:+.2f}, p90 {r['net_p90']/1e6:+.2f})  margin {r['margin_median']:+6.1f}%  "
                  f"lowest cash {r['lowest_cash_median']/1e6:+.2f}M  load {r['load_factor']:.0f}%  "
                  f"charters {r['counts']['charters_flown']:.0f}/{r['counts']['charters_offered']:.0f}", flush=True)
    sample = play(base, world, "casual", 0, args.sessions)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(report(results, base, args, sample, time.time() - t0), encoding="utf-8")
    (OUT.parent / "economy_sim.json").write_text(json.dumps(
        {sc: {p: {k: v for k, v in r.items() if k != "equity_paths"} for p, r in d.items()}
         for sc, d in results.items()}, indent=1, default=float), encoding="utf-8")
    print(f"Wrote {OUT}")
    if args.open:
        webbrowser.open(OUT.as_uri())


if __name__ == "__main__":
    main()
