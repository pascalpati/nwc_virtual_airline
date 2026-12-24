"""Works out a flight from the recorder's samples: Out, Off, On, In, fuel.

The same code runs live (a sample every few seconds) and on the full
recording afterwards. The state is a plain dict, so it can be saved with the
company and picked up again after a restart.

A sample is a dict:
  t    elapsed simulator seconds (pauses excluded)   seg  +1 per new simulator connection
  lat, lon, alt (ft), agl (ft), gs (kt), ias (kt), vs (ft/min)
  fuel (kg), gw (kg)      og  wheels on ground       pb   parking brake set
  eng  engines running    rate simulation rate       slew slew mode on
"""
from __future__ import annotations

import gzip
import json
import math
import zlib
from typing import Iterable, Optional

LIFTOFF_S = 5            # off the ground this long, and climbing away: a take-off
LANDED_S = 4             # on the ground this long: a landing
BOUNCE_S = 10            # back on the ground within this: the same landing
TREND_S = 60             # climb or descent is judged over this long, not on one reading
PARKED_S = 300           # parked with the brake set but engines still reported on
AIRPORT_NM = 6
MAX_RECORDING_BYTES = 80_000_000


def nm(la1: float, lo1: float, la2: float, lo2: float) -> float:
    a, b = math.radians(la1), math.radians(la2)
    h = (math.sin((b - a) / 2) ** 2
         + math.cos(a) * math.cos(b) * math.sin(math.radians(lo2 - lo1) / 2) ** 2)
    return 6880.13 * math.asin(min(1.0, math.sqrt(h)))


def new_state(dep: list, arr: list) -> dict:
    """dep, arr: [lat, lon] of the planned airports."""
    return {"phase": "waiting", "dep": dep, "arr": arr, "times": {}, "fuel": {}, "at": {}, "gw_off": None,
            "added_kg": 0.0, "removed_kg": 0.0, "bounces": 0, "touch_and_go": 0, "max_rate": 1.0,
            "flags": [], "lift": None, "contact": None, "last": None}


def _flag(s: dict, text: str) -> None:
    if text not in s["flags"]:
        s["flags"].append(text)


def _mark(s: dict, name: str, t: float, x: dict) -> None:
    s["times"][name] = round(t, 1)
    s["fuel"][name] = round(x["fuel"], 1)
    s["at"][name] = [round(x["lat"], 5), round(x["lon"], 5)]


def _unmark(s: dict, *names: str) -> None:
    for n in names:
        for k in ("times", "fuel", "at"):
            s[k].pop(n, None)


def feed(s: dict, x: dict) -> bool:
    """Take one sample. True when the phase changed."""
    if abs(x["lat"]) < 0.05 and abs(x["lon"]) < 0.05:
        return False                             # the menu, not a flight
    before, last = s["phase"], s["last"]
    if last and x["seg"] == last["seg"] and x["t"] < last["t"]:
        return False                             # out of order
    if last and x["seg"] != last["seg"]:
        _resumed(s, x)
        last = s["last"]
    elif last:
        _continuity(s, last, x)
    s["max_rate"] = max(s["max_rate"], x["rate"])
    if s["phase"] != "interrupted":
        _phase(s, x)
    _trend(s, x)
    s["last"] = x
    return s["phase"] != before


def _trend(s: dict, x: dict) -> None:
    """Climb, cruise or descent, from the height gained or lost over a minute or more."""
    a = s.get("trend")
    if s["phase"] != "off":
        s["trend"] = None
        return
    if a and 0 <= x["t"] - a["t"] < TREND_S:
        return
    if a and x["t"] > a["t"]:
        fpm, mode = 60 * (x["alt"] - a["alt"]) / (x["t"] - a["t"]), a["mode"]
    else:
        fpm, mode = x["vs"], "Climb"
    if abs(fpm) > 300:
        mode = "Climb" if fpm > 0 else "Descent"
    elif x["agl"] > 10000:
        mode = "Cruise"                          # level lower down: still the climb or descent
    s["trend"] = {"t": x["t"], "alt": x["alt"], "mode": mode}


def _continuity(s: dict, a: dict, b: dict) -> None:
    if s["phase"] in ("waiting", "in"):
        return
    dt = b["t"] - a["t"]
    if b["slew"]:
        _flag(s, "slew mode was used")
    if nm(a["lat"], a["lon"], b["lat"], b["lon"]) > 2 + 1.5 * max(a["gs"], b["gs"], 100) * dt / 3600:
        _flag(s, "the aircraft jumped to another position")
    df = b["fuel"] - a["fuel"]
    if df > 100:
        s["added_kg"] += df
        _flag(s, "fuel was added during the flight")
    elif df < -(200 + 12 * dt):
        s["removed_kg"] -= df
        _flag(s, "fuel was removed during the flight")


def _resumed(s: dict, x: dict) -> None:
    """The simulator or the recorder came back after stopping."""
    a = s["last"]
    if s["phase"] in ("waiting", "in"):
        return
    at_dep = nm(x["lat"], x["lon"], *s["dep"]) <= AIRPORT_NM
    if x["og"] and at_dep and (s["phase"] != "out" or x["pb"]):    # started again from the gate
        keep = {"dep": s["dep"], "arr": s["arr"]}
        s.clear()
        s.update(new_state(**keep))
        _flag(s, "the flight was started again from the departure airport")
        return
    near = nm(a["lat"], a["lon"], x["lat"], x["lon"]) <= 50 and abs(a["alt"] - x["alt"]) <= 5000
    if near and abs(a["fuel"] - x["fuel"]) <= max(1000, 0.1 * a["fuel"]) and a["og"] == x["og"]:
        _flag(s, "the recording was interrupted and continued; the missing time isn't counted")
    else:
        s["phase"] = "interrupted"
        _flag(s, "the flight didn't continue from where it was interrupted")


def _phase(s: dict, x: dict) -> None:
    p = s["phase"]
    if p == "waiting":
        if x["og"] and not x["pb"] and x["gs"] >= 1:
            _mark(s, "out", x["t"], x)
            s["phase"] = "out"
        elif not x["og"]:                        # the recorder started in the air
            _mark(s, "out", x["t"], x)
            _mark(s, "off", x["t"], x)
            s["phase"], s["gw_off"] = "off", x["gw"]
            _flag(s, "the recording started in the air")
        return
    if x["og"]:
        if s["lift"] and p in ("out", "on") :    # a bump, or a hop too short to count
            s["lift"] = None
        if p == "off":
            c = s["contact"]
            if c is None:
                s["contact"] = {"t": x["t"], "since": x["t"], "x": _pos(x)}
            elif c.get("up"):                    # touched again after a bounce
                c.update(since=x["t"])
                c.pop("up")
                s["bounces"] += 1
            elif x["t"] - c["since"] >= LANDED_S:
                _mark(s, "on", c["t"], c["x"])
                s["phase"], s["contact"] = "on", None
                p = "on"
        if p == "on":
            _park(s, x)
        elif p == "in" and not x["pb"] and x["gs"] >= 3:
            _unmark(s, "in")                     # moved again: not parked after all
            s["phase"], s["parked"] = "on", None
        return
    # in the air
    if p == "off":
        c = s["contact"]
        if c:
            c.setdefault("up", x["t"])
            if x["t"] - c["up"] > BOUNCE_S:
                s["contact"] = None              # a touch-and-go or go-around
                s["touch_and_go"] += 1
        return
    if s["lift"] is None:
        s["lift"] = {"t": x["t"], "x": _pos(x), "gw": x["gw"]}
    elif x["t"] - s["lift"]["t"] >= LIFTOFF_S and x["agl"] > 50:
        if p == "out":
            _mark(s, "off", s["lift"]["t"], s["lift"]["x"])
            s["gw_off"] = s["lift"]["gw"]
        else:                                    # took off again after landing
            _unmark(s, "on", "in")
            s["touch_and_go"] += 1
        s["phase"], s["lift"], s["contact"] = "off", None, None


def _pos(x: dict) -> dict:
    return {k: x[k] for k in ("lat", "lon", "fuel")}


def _park(s: dict, x: dict) -> None:
    if not (x["pb"] and x["gs"] < 1):
        s["parked"] = None
        return
    if not s.get("parked"):
        s["parked"] = {"t": x["t"], "x": _pos(x)}
    if not x["eng"] or x["t"] - s["parked"]["t"] >= PARKED_S:
        _mark(s, "in", s["parked"]["t"], s["parked"]["x"])
        s["phase"] = "in"


# ── results ──────────────────────────────────────────────────────────────────

def summary(s: dict, airports: dict, planned: tuple[str, str]) -> dict:
    """Recorded figures for the flight report. Figures that aren't known are None."""
    t, f = s["times"], s["fuel"]
    out = {"times": t, "bounces": s["bounces"], "touch_and_go": s["touch_and_go"], "max_rate": s["max_rate"],
           "flags": list(s["flags"]), "block_hours": None, "air_hours": None, "fuel_kg": None,
           "zfw_kg": None, "landed_at": None, "diverted": False}
    if "in" in t and "out" in t:
        out["block_hours"] = round((t["in"] - t["out"]) / 3600, 3)
        out["fuel_kg"] = round(f["out"] - f["in"] + s["added_kg"] - s["removed_kg"])
    if "on" in t and "off" in t:
        out["air_hours"] = round((t["on"] - t["off"]) / 3600, 3)
    if s["gw_off"] is not None and "off" in f:
        out["zfw_kg"] = round(s["gw_off"] - f["off"])
    if "out" in s["at"] and nm(*s["at"]["out"], *s["dep"]) > AIRPORT_NM:
        out["flags"].append(f"the flight didn't start at {planned[0]}")
    end = s["at"].get("in") or s["at"].get("on")
    if end:
        if nm(*end, *s["arr"]) <= AIRPORT_NM:
            out["landed_at"] = planned[1]
        else:
            out["diverted"] = True
            icao = min(airports, key=lambda i: nm(*end, airports[i]["lat"], airports[i]["lon"]))
            ok = nm(*end, airports[icao]["lat"], airports[icao]["lon"]) <= AIRPORT_NM
            out["landed_at"] = icao if ok else "an airport outside the network"
            out["flags"].append(f"landed at {out['landed_at']}, not {planned[1]}")
    return out


def label(s: dict) -> str:
    """The phase as shown on the board."""
    p, x = s["phase"], s["last"] or {}
    if p == "off":
        mode = (s.get("trend") or {}).get("mode", "Airborne")
        return "Approach" if mode == "Descent" and x.get("agl", 99999) < 3000 else mode
    return {"waiting": "At the gate", "out": "Taxi out", "on": "Taxi in", "in": "Parked",
            "interrupted": "Interrupted"}[p]


def read_recording(blob: bytes) -> tuple[list[dict], list[dict]]:
    """(samples, landing frames) from the recorder's gzip file of JSON lines."""
    try:
        d = zlib.decompressobj(31)
        raw = d.decompress(blob, MAX_RECORDING_BYTES)
        if d.unconsumed_tail:
            raise ValueError("the recording is too large")
    except zlib.error as ex:
        raise ValueError(f"the recording is damaged ({ex})") from ex
    samples, frames = [], []
    for line in raw.decode("utf-8", "replace").splitlines():
        try:
            x = json.loads(line)
        except ValueError:
            continue                             # a line cut short by a crash
        if isinstance(x, dict):
            (frames if x.get("k") == "f" else samples).append(x)
    return [x for x in samples if x.get("k") == "s"], frames


def replay(samples: Iterable[dict], dep: list, arr: list) -> dict:
    s = new_state(dep, arr)
    for x in samples:
        x = clean(x)
        if x:
            feed(s, x)
    return s


NUMBERS = ("t", "lat", "lon", "alt", "agl", "gs", "ias", "vs", "fuel", "gw", "rate")


def clean(x: dict) -> Optional[dict]:
    """A valid sample, or None: the API must not trust what it is sent."""
    try:
        out = {k: float(x[k]) for k in NUMBERS}
        if not all(math.isfinite(v) for v in out.values()) or abs(out["lat"]) > 90 or abs(out["lon"]) > 180:
            return None
        out.update(seg=int(x["seg"]), eng=int(x["eng"]), og=bool(x["og"]), pb=bool(x["pb"]), slew=bool(x.get("slew")))
        return out
    except (KeyError, TypeError, ValueError):
        return None


def landing(frames: list[dict], on_t: Optional[float]) -> Optional[dict]:
    """Touchdown force and sink rate around the first contact."""
    near = [f for f in frames if on_t is not None and on_t - 1 <= f.get("t", -9) <= on_t + BOUNCE_S]
    if not near:
        return None
    sink = [f["vs"] for f in near if not f.get("og") and f["t"] <= on_t + 0.2]
    return {"g": round(max(f["g"] for f in near), 2), "fpm": round(sink[-1]) if sink else None}


def chart(samples: list[dict], frames: list[dict], times: dict, limit: int = 240) -> Optional[dict]:
    """The flight summary's drawings, in seconds after leaving the gate.
    points [s, lat, lon, alt, gs, fuel], rates [rate, from, to], real_s (time at the
    computer), touch [seconds from touchdown, height, g]."""
    t0, t1, on = times.get("out"), times.get("in"), times.get("on")
    if t0 is None or t1 is None:
        return None
    xs = [(c, x.get("w")) for x in samples for c in [clean(x)] if c and t0 <= c["t"] <= t1]
    if len(xs) < 2:
        return None
    points, rates, real, due = [], [], 0.0, 0.0
    for i, (x, w) in enumerate(xs):
        s = x["t"] - t0
        if s >= due or i == len(xs) - 1:
            points.append([round(s), round(x["lat"], 4), round(x["lon"], 4), round(x["alt"]), round(x["gs"]), round(x["fuel"])])
            due = s + (t1 - t0) / limit
        a, wa = xs[i - 1] if i else (x, w)
        if not i or a["seg"] != x["seg"]:
            continue
        if isinstance(w, (int, float)) and isinstance(wa, (int, float)):
            real += max(0, w - wa)
        if rates and rates[-1][0] == x["rate"] and rates[-1][2] == round(a["t"] - t0):
            rates[-1][2] = round(s)
        else:
            rates.append([x["rate"], round(a["t"] - t0), round(s)])
    touch, last = [], -99.0
    for f in frames:
        d = f.get("t", -9e9) - on if on is not None else -99
        if -6 <= d <= 4 and d - last >= 0.1:
            touch.append([round(d, 2), round(max(0.0, f["agl"]), 1), round(f["g"], 2)])
            last = d
    return {"points": points, "rates": rates, "real_s": round(real) or None, "touch": touch}


def thin_track(samples: list[dict], limit: int = 400) -> list[list]:
    step = max(1, len(samples) // limit)
    return [[round(x["lat"], 4), round(x["lon"], 4), round(x["alt"])] for x in samples[::step]]


def pack(lines: Iterable[dict]) -> bytes:
    """The recorder's file format (for tests)."""
    return gzip.compress("\n".join(json.dumps(x) for x in lines).encode())
