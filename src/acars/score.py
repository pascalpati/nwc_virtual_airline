"""Pilot score: compares a recording with the rules in data/pilot_rules.json.

Every limit comes from that file ("n" of each rule), so the page /rules and the
score can't differ. A check returns (part, text): part 1 = full points, 0 = none,
None = couldn't be measured and left out of the total.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Callable, Optional

FILE = Path(__file__).resolve().parents[2] / "data" / "pilot_rules.json"
SWITCHES = ("nav", "bcn", "stb", "ldg", "gear", "flaps", "qnh")      # scored once seen to change on the type
NO_SCORE = ("slew mode", "jumped to another position", "fuel was added", "fuel was removed", "started in the air")
G = 0.51444 / 9.80665                                                  # knots per second to g
NUMBERS = ("t", "alt", "agl", "gs", "ias", "vs", "fuel", "gw", "rate", "bank", "pitch", "hdg", "wind", "wdir")


def rules() -> dict:
    """The rules, with the numbers filled into the texts."""
    r = json.loads(FILE.read_text(encoding="utf-8"))
    for x in _all(r):
        for k in ("full", "part", "how", "limit"):
            if k in x:
                x[k] = x[k].format(**x.get("n", {}))
    return r


def _all(r: dict) -> list[dict]:
    return [x for g in r["phases"] + r["experimental"] for x in g["rules"]]


def _runs(xs: list[dict], bad: Callable[[dict], bool]) -> list[tuple[dict, float]]:
    """Unbroken stretches where bad() holds: (first sample, seconds)."""
    out, start, last = [], None, None
    for x in xs:
        if bad(x):
            start = start or x
        elif start:
            out.append((start, x["t"] - start["t"]))
            start = None
        last = x
    if start:
        out.append((start, last["t"] - start["t"]))
    return out


def _longest(xs: list[dict], bad: Callable[[dict], bool]) -> float:
    return max((s for _, s in _runs(xs, bad)), default=0.0)


def _clean(x: dict) -> Optional[dict]:
    try:
        y = {k: float(x[k]) if k in x else None for k in NUMBERS}
        if any(y[k] is None or not math.isfinite(y[k]) for k in NUMBERS[:9]):
            return None
        y.update({k: x.get(k) for k in SWITCHES + ("stall", "over")}, eng=int(x["eng"]), og=bool(x["og"]), seg=int(x["seg"]))
        return y
    except (KeyError, TypeError, ValueError):
        return None


def _settled(xs: list[dict], key: str, s: float = 3) -> list[tuple[dict, object, object]]:
    """Changes of a lever that then stays put: (sample, from, to). A flap lever
    passes other positions on its way."""
    out, now = [], xs[0][key] if xs else None
    for i, x in enumerate(xs):
        if x[key] == now or x[key] is None:
            continue
        nxt = next((y for y in xs[i:] if y[key] != x[key]), None)
        if nxt is None or nxt["t"] - x["t"] >= s:
            out.append((x, now, x[key]))
            now = x[key]
    return out


class Flight:
    """The recording, cut into the parts the checks look at."""

    def __init__(self, samples: list[dict], frames: list[dict], times: dict, seen: set):
        self.t = times
        self.xs = xs = sorted((c for c in map(_clean, samples) if c), key=lambda x: (x["seg"], x["t"]))
        out, off, on, end = (times[k] for k in ("out", "off", "on", "in"))
        self.frames = sorted((f for f in frames if all(isinstance(f.get(k), (int, float))
                              for k in ("t", "g", "vs", "agl", "bank", "pitch", "ias"))), key=lambda f: f["t"])
        self.block = [x for x in xs if out <= x["t"] <= end]
        self.air = [x for x in xs if off <= x["t"] < on]
        self.roll0 = max((x["t"] for x in xs if off - 90 <= x["t"] < off and x["gs"] < 30), default=off - 45)
        # taxiing in starts once the aircraft has turned off the runway
        hdg = self.air[-1]["hdg"]
        self.slow = min((x["t"] + 15 for x in xs if on < x["t"] <= on + 300 and x["gs"] < 60 and hdg is not None
                         and abs((x["hdg"] - hdg + 180) % 360 - 180) > 25), default=on + 90)
        self.taxi = [x for x in self.block if x["t"] < self.roll0], [x for x in self.block if x["t"] > self.slow]
        self.seen = seen | {k for k in SWITCHES if len({x[k] for x in xs if x[k] is not None}) > 1}
        self.field = self.air[-1]["alt"] - self.air[-1]["agl"]          # height of the runway
        top = max(x["alt"] for x in self.air)
        self.top = top
        self.climb = self.air[:next(i for i, x in enumerate(self.air) if x["alt"] > top - 300)]
        self.down = self.air[max(i for i, x in enumerate(self.air) if x["alt"] > top - 300):]
        self.touch = next((b for a, b in zip(self.frames, self.frames[1:])
                           if abs(b["t"] - on) < 3 and not a.get("og") and b.get("og")), None)

    def has(self, *keys: str) -> bool:
        return all(k in self.seen for k in keys)

    def below(self, ft: float) -> list[dict]:
        """From the last time above this height over the runway until touchdown: the
        approach that ended in the landing. Earlier, abandoned ones don't count."""
        i = max((i for i, x in enumerate(self.air) if x["alt"] - self.field > ft), default=None)
        return [] if i is None else self.air[i + 1:]


UNSEEN = "This switch hasn't been seen to work on this type yet"
NOT_RECORDED = "Not in the recording"


# ── scored checks ────────────────────────────────────────────────────────────

def _checks(f: Flight, n: dict, c: dict) -> dict:
    """id -> (part, what was measured). c: plan, recorded, spec, landing, trusted."""
    out, t, plan, rec, spec = {}, f.t, c["plan"], c["recorded"], c["spec"]

    # ground and departure
    running = [x for x in f.xs if x["t"] <= t["off"]]
    start = max((i for i, x in enumerate(running) if not x["eng"]), default=-1) + 1
    dark = _longest([x for x in running[start:] + [y for y in f.xs if y["t"] > t["off"]] if x["eng"]], lambda x: not x["bcn"])
    out["beacon"] = (None, UNSEEN) if not f.has("bcn") else (
        (1, "On whenever an engine ran") if dark <= n["beacon"]["s"] else (0, f"Off for {_dur(dark)} with an engine running"))
    dark = _longest(f.block, lambda x: x["gs"] > 1 and not x["nav"])
    out["nav"] = (None, UNSEEN) if not f.has("nav") else (
        (1, "On") if dark <= n["nav"]["s"] else (0, f"Off for {_dur(dark)} while moving"))
    k, taxi = n["taxi"], f.taxi[0] + f.taxi[1]
    fast = [max(_longest(p, lambda x: x["gs"] > v + 0.5) for p in f.taxi) > k["s"] for v in (k["kt"], k["half"])]
    out["taxi"] = (0 if fast[1] else 0.5 if fast[0] else 1, f"Up to {max((x['gs'] for x in taxi), default=0):.0f} kt")
    roll = next((x for x in f.xs if x["t"] >= f.roll0), f.air[0])
    out["to_flaps"] = (None, UNSEEN) if not f.has("flaps") else (1, "Set") if roll["flaps"] else (0, "Not set")
    lamps = [(name, bool(roll[key])) for key, name in (("stb", "strobes"), ("ldg", "landing lights")) if f.has(key)]
    off = [name for name, lit in lamps if not lit]
    out["to_lights"] = (None, UNSEEN) if not lamps else (
        1 - len(off) / len(lamps), ("Off: " + " and ".join(off)) if off else " and ".join(a for a, _ in lamps).capitalize() + " on")
    up = next((x["t"] - t["off"] for x in f.air if not x["gear"]), None)
    k = n["gear_up"]
    out["gear_up"] = (None, UNSEEN) if not f.has("gear") else (0, "Stayed down") if up is None else (
        1 if up <= k["s"] else 0.5 if up <= k["half"] else 0, f"{up:.0f} s after lift-off")

    # climb, cruise and descent
    k = n["speed_10k"]
    heavy = f.air[0]["gw"] > k["heavy_pct"] / 100 * spec["mtow_kg"]
    top_t = f.climb[-1]["t"] if f.climb else 0
    low = [x for x in f.air if x["alt"] < k["ft"]]

    def over(v):
        # gaps between the climb and the descent end a stretch
        return max(_longest([x for x in low if x["t"] <= top_t], lambda x: x["ias"] > (max(v, k["heavy"]) if heavy else v)),
                   _longest([x for x in low if x["t"] > top_t], lambda x: x["ias"] > v)) > k["s"]
    out["speed_10k"] = (None, "Never below 10,000 ft") if not low else (
        0 if over(k["half"]) else 0.5 if over(k["kt"] + k["tol"]) else 1,
        f"Up to {max(x['ias'] for x in low):.0f} kt" + (" (heavy take-off)" if heavy else ""))
    k = n["ldg_10k"]
    if not f.has("ldg"):
        out["ldg_10k"] = (None, UNSEEN)
    elif f.top <= k["off"]:
        out["ldg_10k"] = (None, f"The flight stayed below {k['off']:,} ft")
    else:
        lit = _longest([x for x in f.air if x["agl"] > 3000], lambda x: x["alt"] > k["off"] and x["ldg"]) > k["s"]
        dark = _longest(f.down, lambda x: x["alt"] < k["on"] and not x["ldg"]) > k["s"]
        said = [(x, b) for x, _, b in _settled([x for x in f.air], "ldg")]
        text = ", ".join(f"{'on' if b else 'off'} at {x['alt']:,.0f} ft" for x, b in said[:4]) or "never switched in flight"
        out["ldg_10k"] = (1 - (lit + dark) / 2, text.capitalize())
    k, high = n["std"], [x for x in f.air if x["alt"] > 20000 and abs(x["vs"]) < 300 and x["qnh"] is not None]
    wrong = _longest(high, lambda x: abs(x["qnh"] - k["hpa"]) > k["tol"])
    out["std"] = (None, "No cruise above 20,000 ft") if not high else (None, UNSEEN) if not f.has("qnh") else (
        (1, f"{k['hpa']} hPa") if wrong <= k["s"] else (0, f"Not {k['hpa']} hPa for {_dur(wrong)}"))
    fly = [x for x in f.air if x["agl"] > 50]
    stall, fast = any(x["stall"] for x in fly), sum(s for _, s in _runs(fly, lambda x: bool(x["over"])))
    out["warnings"] = (None, NOT_RECORDED) if fly[0]["stall"] is None else (
        0 if stall or fast > n["warnings"]["s"] else 1,
        "Stall warning" if stall else f"Overspeed for {_dur(fast)}" if fast else "None")
    k, fr = n["gentle"], [x for x in f.frames if not x.get("og") and x["agl"] > 50]
    if f.air[0]["bank"] is None:
        out["gentle"] = (None, NOT_RECORDED)
    else:
        def rough(bank, g):
            return max(_longest(fly, lambda x: abs(x["bank"]) > bank),
                       _longest(fr, lambda x: not g[0] <= x["g"] <= g[1])) >= k["s"]
        text = f"Bank up to {max(abs(x['bank']) for x in fly):.0f}°"
        if fr:
            text += f", {min(x['g'] for x in fr):.2f} to {max(x['g'] for x in fr):.2f} g near the ground"
        out["gentle"] = (0 if rough(k["half_bank"], k["half_g"]) else 0.5 if rough(k["bank"], k["g"]) else 1, text)

    # approach
    unstable = []
    at500 = (f.below(500) or [None])[0]

    def gate(key, bad, text, name):
        """Full points when steady from the upper height, half from the lower one."""
        k = n[key]
        hi, lo = f.below(k["ft"]), f.below(k["half"])
        if not hi or not lo:
            return None, "The approach started too low"
        a, b = (_longest(z, bad) > k["s"] for z in (hi, lo))
        if any(s > k["s"] and x["t"] <= at500["t"] <= x["t"] + s for x, s in _runs(hi, bad)):
            unstable.append(name)
        return (0 if b else 0.5 if a else 1), text(hi).replace("-", "−")
    last = f.air[-1]
    ready = [x for x in f.air if x["t"] > t["on"] - 1800]
    cfg = max((x["alt"] - f.field for x, *_ in _settled(ready, "gear") + _settled(ready, "flaps")), default=None, key=lambda h: -h)
    if not f.has("gear", "flaps"):
        out["config"] = (None, UNSEEN)
    elif not last["gear"] or not last["flaps"]:
        out["config"] = (0, "Landed without " + ("gear" if not last["gear"] else "flaps"))
        unstable.append("gear or flaps")
    else:
        out["config"] = gate("config", lambda x: not x["gear"] or x["flaps"] != last["flaps"],
                             lambda z: "Set" if cfg is None else f"Last change at {cfg:,.0f} ft", "gear or flaps")
    final = [x["ias"] for x in f.below(500) if x["agl"] > 50]
    mean = sum(final) / len(final) if final else last["ias"]
    k = n["app_speed"]
    out["app_speed"] = gate("app_speed", lambda x: x["agl"] > 50 and abs(x["ias"] - mean) > k["kt"],
                            lambda z: f"{min(x['ias'] for x in z if x['agl'] > 50 or x is z[0]) - mean:+.0f} to "
                                      f"{max(x['ias'] for x in z) - mean:+.0f} kt around {mean:.0f} kt", "speed")
    lim = n["app_sink"]["fpm"]
    out["app_sink"] = gate("app_sink", lambda x: x["agl"] > 50 and (x["vs"] < -lim or x["vs"] > 100),
                           lambda z: f"Up to {-min(x['vs'] for x in z):,.0f} ft/min"
                                     + (", climbed on the way" if _longest(z, lambda x: x["agl"] > 50 and x["vs"] > 100) > 2 else ""),
                           "descent rate")
    k, z = n["app_bank"], f.below(n["app_bank"]["ft"])
    out["app_bank"] = (None, NOT_RECORDED) if not z or z[0]["bank"] is None else (
        next((p for p, v in ((1, k["deg"]), (0.5, k["half"])) if _longest(z, lambda x: abs(x["bank"]) > v) <= k["s"]), 0),
        f"Up to {max(abs(x['bank']) for x in z):.0f}°")

    # landing
    k, land = n["touch"], c["landing"]
    if not land:
        out["touch"] = (None, NOT_RECORDED)
    else:
        g, windy = land["g"], (last["wind"] or 0) >= k["wind_kt"]
        good = k["windy"] if windy else k["full"]
        out["touch"] = (k["parts"][0] if g < k["soft"] else 1 if g <= good else k["parts"][1] if g <= k["ok"]
                        else k["parts"][2] if g <= k["firm"] else 0, f"{g:.2f} g")
    b = rec["bounces"]
    out["bounce"] = (1 if not b else 1 / 3 if b == 1 else 0, f"{b} bounce{'s' if b > 1 else ''}" if b else "None")
    k, d = n["attitude"], f.touch
    out["attitude"] = (None, NOT_RECORDED) if not d else (
        0 if d["pitch"] >= 0 or abs(d["bank"]) > k["half"] else 0.5 if abs(d["bank"]) > k["bank"] else 1,
        f"Nose {abs(d['pitch']):.0f}° {'up' if d['pitch'] < 0 else 'down'}, bank {abs(d['bank']):.0f}°")

    # company rules
    out["arrive"] = (0, f"Landed at {rec['landed_at']}") if rec["diverted"] else (1, f"Parked at {rec['landed_at']}")
    want = plan["zfw_kg"] - max(0, plan["cargo_kg"] - plan["carried_kg"])
    if not c["trusted"] or not rec["zfw_kg"]:
        out["load"] = (None, "The weight reading of this type hasn't been checked yet")
    else:
        dev = 100 * (rec["zfw_kg"] / want - 1)
        out["load"] = (1 if abs(dev) <= n["load"]["pct"] else 0, f"{rec['zfw_kg'] / 1000:.1f} t, plan {want / 1000:.1f} t")
    tow, lw = f.air[0]["gw"], last["gw"]
    out["weights"] = (1 if tow <= spec["mtow_kg"] and lw <= spec["mlw_kg"] else 0,
                      f"Take-off {tow / 1000:.1f} of {spec['mtow_kg'] / 1000:.1f} t, landing {lw / 1000:.1f} of {spec['mlw_kg'] / 1000:.1f} t")
    k, left = n["reserve"], f.block[-1]["fuel"]
    burn = (f.air[0]["fuel"] - last["fuel"]) / max(1, t["on"] - t["off"])               # kg/s
    minutes, planned = left / burn / 60 if burn > 0 else 0, plan["ramp_fuel_kg"] - plan["fuel_kg"]
    out["reserve"] = (None, NOT_RECORDED) if burn <= 0 else (
        1 if minutes >= k["min"] and left >= k["pct"] / 100 * planned else 0,
        f"{left / 1000:.1f} t left, about {minutes:.0f} min; plan {planned / 1000:.1f} t")

    def near(key, dev):
        return 1 if dev <= n[key].get("pct", n[key].get("min")) else 0.5 if dev <= n[key]["half"] else 0
    dev = 100 * (rec["fuel_kg"] / plan["fuel_kg"] - 1)                                  # using less is never a fault
    out["fuel_plan"] = (near("fuel_plan", dev), f"{abs(dev):.1f}% {'over' if dev > 0 else 'under'} plan")
    dev = 60 * (rec["block_hours"] - plan["block_hours"])
    out["time_plan"] = (near("time_plan", dev), f"{abs(dev):.0f} min {'over' if dev > 0 else 'under'} plan")
    most = max(x["eng"] for x in f.air)
    warm = t["off"] - max((x["t"] for x in running if x["eng"] < most), default=running[0]["t"] if running else t["off"])
    after = [x for x in f.xs if x["t"] >= t["on"]]
    stop = next((x["t"] for x in after if x["eng"] < most), None)
    cool = (stop or after[-1]["t"]) - t["on"]
    ok = [warm >= n["engines"]["s"], cool >= n["engines"]["s"] or stop is None]
    out["engines"] = (sum(ok) / 2, f"{_dur(warm)} before take-off, {_dur(cool)} after landing")
    k = n["rate"]
    quick = _runs(f.air, lambda x: x["agl"] < k["ft"] and x["rate"] != 1)
    out["rate"] = (0, f"{max(x['rate'] for x in f.air if x['agl'] < k['ft']):g}x") if any(s > k["s"] for _, s in quick) else (1, "1x")
    return dict(out, _unstable=unstable)


def _dur(s: float) -> str:
    return f"{s:.0f} s" if s < 120 else f"{s / 60:.0f} min"


# ── experimental checks ──────────────────────────────────────────────────────

def _experiments(f: Flight, n: dict, code: str) -> dict:
    """id -> (inside the starting limit or None, text, value to compare later)."""
    out, t = {}, f.t
    if not f.air or f.air[0]["bank"] is None:
        return out
    lift = next((b for a, b in zip(f.frames, f.frames[1:]) if abs(b["t"] - t["off"]) < 12 and a.get("og") and not b.get("og")), None)
    if lift:
        w = [x for x in f.frames if lift["t"] - 6 <= x["t"] <= lift["t"]]
        rate, j = 0.0, 0
        for i, a in enumerate(w):                                      # steepest full second
            while j < len(w) and w[j]["t"] - a["t"] < 1:
                j += 1
            if j < len(w):
                rate = max(rate, (a["pitch"] - w[j]["pitch"]) / (w[j]["t"] - a["t"]))
        k = n["rotation"]
        out["rotation"] = (k["lo"] <= round(rate, 1) <= k["hi"], f"{rate:.1f}° per second", round(rate, 2))
        td = -f.touch["pitch"] if f.touch else None
        out["tail"] = (None, f"Nose {-lift['pitch']:.1f}° up at lift-off" + (f", {td:.1f}° at touchdown" if td is not None else ""),
                       [-lift["pitch"], td])
    k, top, loss = n["height_loss"], -1e9, 0.0
    for x in f.air:
        if x["t"] <= t["off"] + k["s"]:
            top = max(top, x["alt"])
            loss = max(loss, top - x["alt"])
    out["height_loss"] = (loss <= k["ft"], f"{loss:,.0f} ft lost", round(loss))
    k, z = n["low_sink"], f.below(n["low_sink"]["bands"][0][0])
    if z:
        w = min(z, key=lambda x: x["vs"])
        bad = any(_longest(z, lambda x: x["agl"] < h and x["vs"] < -v) > k["s"] for h, v in k["bands"])
        out["low_sink"] = (not bad, f"Up to {-w['vs']:,.0f} ft/min at {w['agl']:,.0f} ft", round(-w["vs"]))
    peak, rto = 0.0, 0.0
    for x in f.taxi[0]:
        peak = x["gs"] if x["gs"] > peak else peak
        if x["gs"] < 20:
            rto, peak = max(rto, peak), 0.0
    if rto > n["rto"]["kt"]:
        out["rto"] = (None, f"Stopped from {rto:.0f} kt", round(rto))
    last = f.air[-1]
    if None not in (last["wind"], last["wdir"], last["hdg"]):
        a = math.radians(last["wdir"] - last["hdg"])
        head, cross = last["wind"] * math.cos(a), abs(last["wind"] * math.sin(a))
        out["wind"] = (-head <= n["wind"]["tail"], f"{abs(head):.0f} kt {'head' if head >= 0 else 'tail'}wind, {cross:.0f} kt crosswind",
                       [round(head), round(cross)])
    fifty = next((x for x in f.frames if f.touch and f.touch["t"] - 30 < x["t"] < f.touch["t"] and x["agl"] <= 50), None)
    if fifty:
        s, k = f.touch["t"] - fifty["t"], n["flare"]
        out["flare"] = (k["lo"] <= s <= k["hi"], f"{s:.1f} s", round(s, 1))
    moves = _settled(f.air, "flaps") if f.has("flaps") else []
    gear = _settled(f.air, "gear") if f.has("gear") else []
    ext = [(x, "flaps") for x, a, b in moves if b > a] + [(x, "gear") for x, a, b in gear if b]
    if ext:
        out["flap_speed"] = (None, "Fastest: " + ", ".join(
            f"{name} at {max(x['ias'] for x, m in ext if m == name):.0f} kt" for name in ("flaps", "gear") if any(m == name for _, m in ext)),
            {str(b): round(x["ias"]) for x, a, b in moves if b > a})
    k, roll = n["braking"], [x for x in f.xs if t["on"] <= x["t"] <= t["on"] + 90]
    pull = max((((a["gs"] - b["gs"]) / (b["t"] - a["t"]) * G, a["gs"], b["gs"]) for i, a in enumerate(roll) for b in roll[i + 1:i + 8]
                if k["s"] <= b["t"] - a["t"] < k["s"] + 1), default=None)
    if pull:
        lim = k["limit_g"].get(code)
        out["braking"] = (None if lim is None else pull[0] <= lim + k["tol"],
                          f"{pull[0]:.2f} g, from {pull[1]:.0f} to {pull[2]:.0f} kt" + (f"; limit {lim:.2f} g" if lim else ""), round(pull[0], 3))
    turn = 0.0
    for p in f.taxi:
        for a, b in zip(p, p[4:]):
            d = b["t"] - a["t"]
            if 0 < d < 12 and a["gs"] > 2 and abs((b["hdg"] - a["hdg"] + 180) % 360 - 180) / d > n["turns"]["deg_s"]:
                turn = max(turn, b["gs"])
    if turn:
        out["turns"] = (turn <= n["turns"]["kt"] + 0.5, f"Up to {turn:.0f} kt", round(turn))
    lowest = around = 1e9                             # a go-around: low, then up again by 500 ft
    for x in f.down:
        lowest = min(lowest, x["alt"])
        if lowest < f.field + 3000 and x["alt"] > lowest + 500:
            around = 0
    level = sum(b["t"] - a["t"] for a, b in zip(f.down, f.down[1:]) if abs(a["vs"]) < 300 and a["alt"] < f.top - 1000 and a["agl"] > 1000)
    out["cdo"] = (None, "Not judged after a go-around", None) if not around else (
        level <= n["cdo"]["s"], f"{_dur(level)} level", round(level))
    late = [x for x, *_ in moves + gear if x["t"] > t["on"] - 1800 and x in f.down]
    if late:
        h, k = min(x["alt"] - f.field for x in late), n["config_early"]
        out["config_early"] = (k["lo"] <= h <= k["hi"], f"Set at {h:,.0f} ft", round(h))
    first = next((x for x in f.air if x["flaps"] < f.air[0]["flaps"] and x["t"] < t["off"] + 900), None) if moves else None
    if first:
        k = n["flaps_up"]
        out["flaps_up"] = (k["lo"] <= first["agl"] <= k["hi"], f"From {first['agl']:,.0f} ft", round(first["agl"]))
    most = max(x["eng"] for x in f.air)
    alone = sum(b["t"] - a["t"] for a, b in zip(f.taxi[1], f.taxi[1][1:]) if 0 < a["eng"] < most and a["gs"] > 1)
    out["one_engine"] = (None, f"Used for {_dur(alone)}" if alone > 30 else "Not used", round(alone))
    return out


def _promoted(ex: dict, n: dict, code: str) -> dict:
    """Checks that began as experiments and now count: (part, text) from the value they measured."""
    lim = n["braking"]["limit_g"].get(code)
    steps = {"height_loss": (n["height_loss"]["ft"],) * 2, "turns": (n["turns"]["kt"], n["turns"]["half"]),
             "cdo": (n["cdo"]["s"], n["cdo"]["half"]),
             "braking": lim and (lim + n["braking"]["tol"], lim + n["braking"]["half"])}
    out = {"turns": (None, "No tight turns")}
    for k, step in steps.items():
        if k in ex:
            _, text, v = ex[k]
            out[k] = (None if v is None or not step else 1 if v <= step[0] else 0.5 if v <= step[1] else 0, text)
    return out


# ── the result ───────────────────────────────────────────────────────────────

def score(samples: list[dict], frames: list[dict], report: dict, spec: dict, code: str,
          trusted: bool, seen: Optional[set] = None) -> dict:
    """The pilot score of a filed flight, or {"none": why}. report: the stored report
    (plan, recorded, landing). seen: switches earlier flights of this type have used."""
    r, rec = rules(), report["recorded"]
    base = {"version": r["version"]}
    why = next((x for x in rec["flags"] if any(w in x for w in NO_SCORE)), None)
    if report.get("source") != "ACARS":
        return dict(base, none="This flight was filed by hand, so there is nothing to score.")
    if why:
        return dict(base, none=f"No score: {why}.")
    if any(k not in rec["times"] for k in ("out", "off", "on", "in")) or None in (rec["fuel_kg"], rec["block_hours"]):
        return dict(base, none="No score: the recording is incomplete.")
    f = Flight(samples, frames, rec["times"], set(seen or ()))
    end = f.below(1000) or f.air[-60:]
    if any(b["seg"] != a["seg"] or b["t"] - a["t"] > 30 for a, b in zip(end, end[1:])):
        return dict(base, none="No score: the recording has a gap during the approach or landing.")
    n = {x["id"]: x.get("n", {}) for x in _all(r)}
    got = _checks(f, n, {"plan": report["plan"], "recorded": rec, "spec": spec, "landing": report.get("landing"), "trusted": trusted})
    unstable = got.pop("_unstable")
    ex = _experiments(f, n, code)
    got.update(_promoted(ex, n, code))
    phases, earned, possible = [], 0.0, 0
    for i, p in enumerate(r["phases"]):
        rows = []
        for x in p["rules"]:
            part, text = got.get(x["id"], (None, "ACARS doesn't record this yet"))
            pts = None if part is None else x["points"] * part
            rows.append({"id": x["id"], "name": x["name"], "points": x["points"], "full": x["full"], "text": text,
                         "earned": pts if pts is None else round(pts, 1)})
        can = sum(x["points"] for x in rows if x["earned"] is not None)
        have = sum(x["earned"] for x in rows if x["earned"] is not None)
        halved = p["name"] == "Approach" and bool(unstable)
        lost = have / 2 if halved else 0
        have -= lost
        phases.append({"name": p["name"], "points": p["points"], "possible": can, "earned": round(have, 1),
                       "halved": round(lost, 1), "rules": rows})
        earned, possible = earned + have, possible + can
    notes, land, d = [], report.get("landing") or {}, f.touch or {}
    total = round(100 * earned / possible)
    if unstable:
        notes.append(f"Unstable at 500 ft ({', '.join(unstable)}): the approach points are halved. Going around would have cost nothing.")
    if land.get("g", 0) > 3 or (land.get("fpm") or 0) < -2000 or d.get("pitch", -1) > 3 or abs(d.get("bank", 0)) > 20:
        total = 0
        notes.append("This landing counts as a crash: score 0.")
    elif land.get("g", 0) > 2.2:
        notes.append("Heavy landing, over 2.2 g: the aircraft would need an inspection.")
    trials = [{"id": x["id"], "name": x["name"], "limit": x["limit"], "ok": ex[x["id"]][0], "text": ex[x["id"]][1], "value": ex[x["id"]][2]}
              for g in r["experimental"] for x in g["rules"] if x["id"] in ex]
    band = next(b for b in r["bands"] if b[0] <= total <= b[1])
    return dict(base, total=total, band=band[2], meaning=band[3], earned=round(earned, 1), possible=possible, phases=phases, notes=notes,
                experiments=trials, reputation=round((total - 70) / 20, 1), seen=sorted(f.seen), trial_flights=r["trial_flights"])
