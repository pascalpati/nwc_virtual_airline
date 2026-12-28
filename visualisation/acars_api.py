"""ACARS on the dispatch board (docs/acars_design.md).

For the page:      /api/flight/plan, /release, /cancel, /file, GET /api/flight,
                   GET /api/flights/<id>
For the recorder:  GET /api/acars/flight, POST /api/acars/live, /recording

The recorder can report a flight but can't move money: only /api/flight/file,
pressed on the page, settles a leg.
"""
from __future__ import annotations

import json
import math
import re
import time
from pathlib import Path

from flask import jsonify, request

from src.acars import score, tracker
from src.acars.plan import read_plan

PROFILES = json.loads((Path(__file__).resolve().parents[1] / "data" / "acars_profiles.json")
                      .read_text(encoding="utf-8"))["types"]
MAX_UPLOAD = 25_000_000
TRAIL_NM = 5
SILENT_S = 60              # no word from the recorder for this long in flight: connection lost
IDLE_SILENT_S = 150        # it calls once a minute when nothing is released
CONTACT: dict = {"at": 0.0, "sim": False, "title": "", "flown": 0.0}     # last word from the recorder; "flown": last live sample


def register(app, co, lock, board, error, navigraph_auth, navigraph_lost, simbrief_legs) -> None:
    """Add the routes. The helpers come from dispatch_board.py."""

    def folder(fid: str) -> Path:
        return co().path.parent / "flights" / fid

    def heard(sim: bool, title: str) -> None:
        CONTACT.update(at=time.time(), sim=bool(sim), title=str(title or "")[:120])

    # ── plan and release ─────────────────────────────────────────────────────
    @app.post("/api/flight/plan")
    def flight_plan():
        """Make the next leg's SimBrief plan (mode generate) or only read it back (mode read)."""
        from src.economy.engine import Leg, Mission
        from src.integrations.simbrief_client import dispatch_url_for, generate_plan_for
        body = request.get_json(force=True)
        with lock:
            i = co().next_leg()
            if i is None:
                return error("no accepted mission")
            if co().flight:
                return error("this leg is already released: cancel the release to plan it again")
            x, af = co().mission["legs"][i], co()._airframe()
            try:
                leg = simbrief_legs(Mission(af, [Leg(x["o"], x["d"], x["jobs"], x["payload_kg"])]))[0]
            except ValueError as ex:
                return error(str(ex))
        form, _ = dispatch_url_for(leg["o"], leg["d"], leg["sb"], leg["ids"], leg["cargo_kg"])
        auth = navigraph_auth()
        if not auth:
            return jsonify({"error": "No SimBrief plan, no flight: sign in to Navigraph so the board can "
                                     "make and read the plan."}), 400
        started, static_id = time.time(), leg["ids"]["static_id"]
        try:
            if body.get("mode") != "read":
                generate_plan_for(leg["o"], leg["d"], leg["sb"], leg["ids"], leg["cargo_kg"], auth)
            for wait in (0, 2, 4):               # a new plan can take a moment to appear
                time.sleep(wait)
                plan = read_plan(static_id, auth)
                if plan and (body.get("mode") == "read" or plan["made_at"] > started - 120):
                    break
        except Exception as ex:
            navigraph_lost(ex)
            return jsonify({"error": f"SimBrief: {ex}", "form_url": form}), 400
        if not plan:
            return jsonify({"error": "SimBrief has no plan for this leg yet.", "form_url": form}), 400
        with lock:
            if co().next_leg() != i or co().flight or co()._airframe().name != af.name:
                return error("the mission changed meanwhile: plan again")
            why = co().set_plan(plan)
            if why:
                return jsonify({"error": why, "form_url": form}), 400
            return jsonify(board())

    @app.post("/api/flight/release")
    def flight_release():
        with lock:
            try:
                co().release(bool(request.get_json(force=True).get("leave_behind")))
            except (RuntimeError, ValueError) as ex:
                return error(str(ex))
            return jsonify(board())

    @app.post("/api/flight/cancel")
    def flight_cancel():
        with lock:
            fl = co().flight
            if not fl:
                return error("no released flight")
            if flying(fl) and not (request.get_json(silent=True) or {}).get("sure"):
                return error("the flight is in the air")
            on = fl["track"]["at"].get("on")      # back at the departure airport: nothing was delivered
            if on and tracker.nm(*on, *fl["track"]["dep"]) > tracker.AIRPORT_NM:
                return error("the flight has landed: file its report")
            co().cancel_flight()
            return jsonify(board())

    def flying(fl: dict) -> bool:
        """In the air right now: live samples keep coming. A connected recorder alone
        doesn't mean that; it also calls while MSFS is closed or in its menu."""
        return fl["track"]["phase"] == "off" and time.time() - CONTACT["flown"] < SILENT_S

    def trail(fl: dict, x: dict) -> None:
        """The flown track for the map, a point every few miles."""
        if fl["track"]["phase"] == "interrupted" or tracker.in_menu(x):
            return
        path = fl.setdefault("path", [])
        if fl["track"]["phase"] == "waiting":
            path.clear()
        elif not path or tracker.nm(*path[-1][:2], x["lat"], x["lon"]) >= TRAIL_NM:
            path.append([round(x["lat"], 4), round(x["lon"], 4), round(x["alt"])])

    # ── what the page shows ──────────────────────────────────────────────────
    def status() -> dict:
        ago = time.time() - CONTACT["at"]
        fl = co().flight
        quiet = SILENT_S if fl and fl["seq"] >= 0 else IDLE_SILENT_S
        if ago > quiet:
            state = "lost" if fl and fl["seq"] >= 0 and fl["track"]["phase"] != "in" else "off"
        elif not CONTACT["sim"]:
            state = "no_sim"
        else:
            state = "recording" if fl and fl["seq"] >= 0 else "ready"
        return {"state": state, "aircraft": CONTACT["title"] if state in ("ready", "recording") else ""}

    def checks(fl: dict) -> list[dict]:
        """Before departure: warnings, not blocks. ok None = can't tell."""
        x, p = fl["track"]["last"], fl["plan"]
        if not x:
            return []
        name = CONTACT["title"].upper()
        known = any(m.upper() in name for m in PROFILES[fl["code"]]["match"]) if name else None
        dist = tracker.nm(x["lat"], x["lon"], *fl["track"]["dep"])
        zfw, tol = x["gw"] - x["fuel"], max(500, 0.02 * p["zfw_kg"])
        want = p["zfw_kg"] - max(0, p["cargo_kg"] - p["carried_kg"])
        return [
            {"ok": known, "text": f"Aircraft: {CONTACT['title'] or 'not reported'}"},
            {"ok": dist <= tracker.AIRPORT_NM, "text": f"At {fl['o']}" if dist <= tracker.AIRPORT_NM
                else f"{dist:,.0f} nm from {fl['o']}"},
            {"ok": abs(zfw - want) <= tol, "text": f"Zero-fuel weight {zfw / 1000:.1f} t, plan {want / 1000:.1f} t"},
            {"ok": x["fuel"] >= 0.98 * p["ramp_fuel_kg"],
             "text": f"Fuel {x['fuel'] / 1000:.1f} t, plan {p['ramp_fuel_kg'] / 1000:.1f} t"},
        ]

    def carried(fl: dict, rec: dict) -> int:
        """Cargo to be paid for: the simulator's reading once this type's payload is trusted."""
        p = fl["plan"]
        full = p["carried_kg"]
        if not full or rec["zfw_kg"] is None or not PROFILES[fl["code"]].get("payload_checked"):
            return round(full)
        short = p["zfw_kg"] - rec["zfw_kg"]
        return round(full if short <= max(500, 0.02 * p["zfw_kg"]) else max(0, full - short))

    def recorded(fl: dict) -> dict:
        rec = tracker.summary(fl["track"], co().e.w.airports, (fl["o"], fl["d"]))
        rec["landing"] = fl.get("landing")
        burn, plan = rec["fuel_kg"], fl["plan"]["fuel_kg"]
        rec["fuel_ok"] = burn is not None and 0.4 * plan <= burn <= 2.5 * plan
        if burn is not None and not rec["fuel_ok"]:
            rec["flags"].append(f"the recorded fuel burn ({burn:,} kg) is far from the plan; the plan is used instead")
        return rec

    def flight_view() -> dict:
        fl = co().flight
        if not fl:
            return {"acars": status(), "flight": None}
        tr, p = fl["track"], fl["plan"]
        x, rec = tr["last"], recorded(fl)
        v = {"id": fl["id"], "airframe": fl["airframe"], "code": fl["code"], "path": fl.get("path", []), "o": fl["o"], "d": fl["d"], "leg": fl["leg"], "plan": p, "phase": tr["phase"],
             "label": tracker.label(tr), "flying": flying(fl), "stopped": None, "final": fl["final"], "recorded": rec, "checks": checks(fl), "live": None,
             "start": {"block_hours": rec["block_hours"] or p["block_hours"],
                       "fuel_kg": rec["fuel_kg"] if rec["fuel_ok"] else p["fuel_kg"],
                       "payload_kg": carried(fl, rec), "diverted": rec["diverted"]}}
        if x and tr["phase"] in ("out", "off", "on", "interrupted") and time.time() - CONTACT["flown"] >= SILENT_S:
            v["stopped"] = {"at": fl.get("heard_at"), "in_air": not x["og"], "alt": round(x["alt"]), "fuel_kg": round(x["fuel"]),
                            "nm": tracker.RESUME_NM, "ft": tracker.RESUME_FT, "fuel_tol_kg": round(tracker.resume_fuel(x))}
        if x:
            togo = tracker.nm(x["lat"], x["lon"], *tr["arr"])
            v["live"] = {"alt": round(x["alt"]), "gs": round(x["gs"]), "vs": round(x["vs"]), "fuel_kg": round(x["fuel"]),
                         "rate": x["rate"], "togo_nm": round(togo), "lat": x["lat"], "lon": x["lon"],
                         "block_hours": round((x["t"] - tr["times"]["out"]) / 3600, 2) if "out" in tr["times"] else 0,
                         "eta_min": round(60 * togo / x["gs"] / max(x["rate"], 0.25))
                         if tr["phase"] == "off" and x["gs"] > 100 else None}
        return {"acars": status(), "flight": v}

    @app.get("/api/flight")
    def flight_get():
        with lock:
            return jsonify(flight_view())

    # ── the report ───────────────────────────────────────────────────────────
    @app.post("/api/flight/file")
    def flight_file():
        """Settle the leg. Without a complete recording this is filing by hand."""
        body = request.get_json(force=True)
        with lock:
            fl = co().flight
            if not fl:
                return error("no released flight")
            view, rec = flight_view()["flight"], recorded(fl)
            start, p = view["start"], fl["plan"]
            by_hand = fl["track"]["phase"] != "in"
            if by_hand and not body.get("by_hand"):
                return error("the flight isn't finished yet")
            if by_hand and flying(fl):
                return error("the flight is in the air")
            try:
                val = {k: float(body.get(k, start[k])) for k in ("block_hours", "fuel_kg", "payload_kg")}
            except (TypeError, ValueError):
                return error("enter numbers for block time, fuel and cargo")
            if not all(math.isfinite(v) for v in val.values()) or not 0.1 <= val["block_hours"] <= 30:
                return error("the block time must be between 0.1 and 30 hours")
            if not 0 < val["fuel_kg"] <= 5 * p["fuel_kg"]:
                return error("the fuel burned doesn't look right for this flight")
            if not 0 <= val["payload_kg"] <= p["carried_kg"] + 1:
                return error(f"the cargo can't be more than the {p['carried_kg'] / 1000:.1f} t released")
            note = str(body.get("note") or "").strip()[:300]
            changed = (abs(val["block_hours"] - start["block_hours"]) > 0.02
                       or abs(val["fuel_kg"] - start["fuel_kg"]) > 20 or abs(val["payload_kg"] - start["payload_kg"]) > 20
                       or bool(body.get("diverted", start["diverted"])) != start["diverted"])
            if (changed or by_hand) and not note:
                return error("give a short reason for " + ("filing by hand" if by_hand else "changing the recorded figures"))
            val["diverted"] = bool(body.get("diverted", start["diverted"]))
            day, before, legs = co().e.day, co().e.reputation, len(co().mission["legs"])
            res, done = co().file_flight(val)
            top, e = co().minimum_hire, co().e
            profit = round(res.profit - top)
            money = {k: round(getattr(res, k)) for k in ("revenue", "commission", "hire", "fuel", "fees", "insurance")}
            money.update(minimum_hire=round(top), profit=profit)
            company = {"reputation": round(e.reputation, 1), "reputation_change": round(e.reputation - before, 1),
                       "equity": round(e.equity), "pays_day": day + e.p["company"]["receivable_days"] if res.revenue else None}
            short = {"id": fl["id"], "day": day, "o": fl["o"], "d": fl["d"], "airframe": fl["airframe"], "code": fl["code"],
                     "block_hours": round(val["block_hours"], 2), "plan_block_hours": round(p["block_hours"], 2),
                     "fuel_kg": round(val["fuel_kg"]), "plan_fuel_kg": p["fuel_kg"], "payload_kg": round(val["payload_kg"]),
                     "profit": profit, "source": "by hand" if by_hand else "ACARS",
                     "changed": changed, "diverted": val["diverted"], "landing": fl.get("landing")}
            co().flights.append(short)
            co().save()
            if done:
                co().next_day()                   # the report above is still about the day flown
            try:                                  # the money is settled: a full disk must not undo it
                folder(fl["id"]).mkdir(parents=True, exist_ok=True)
                (folder(fl["id"]) / "report.json").write_text(json.dumps(dict(
                    short, plan=p, recorded=rec, filed=val, note=note, track=fl.get("path", []),
                    money=money, company=company, done=done, leg=fl["leg"], legs=legs)), encoding="utf-8")
            except OSError as ex:
                print(f"ACARS: report {fl['id']} not written ({ex})")
            return jsonify({"id": fl["id"], "profit": profit, "done": done, "board": board()})

    @app.get("/api/flights/<fid>")
    def flight_report(fid: str):
        f = folder(fid) / "report.json"
        if not re.fullmatch(r"[0-9]{8}-[0-9]{6}-[A-Z0-9]{3,4}-[A-Z0-9]{3,4}", fid) or not f.exists():
            return error("no such flight", 404)
        rep = json.loads(f.read_text(encoding="utf-8"))
        old = "money" not in rep
        rated = rep.get("score", {}).get("version") == score.rules()["version"]
        if "chart" in rep and not old and rated:
            return jsonify(rep)
        if not rated:                             # scored when first looked at, and again when the rules change
            rep["score"] = rate(fid, rep)
        if "chart" not in rep:                    # drawn once, when first looked at
            rep["chart"] = None
            try:
                samples, frames = on_clock(rep, (folder(fid) / "recording.jsonl.gz").read_bytes())
                rep["chart"] = tracker.chart(samples, frames, rep["recorded"]["times"])
            except FileNotFoundError:
                pass                              # filed by hand
            except (OSError, ValueError, KeyError, TypeError) as ex:
                print(f"ACARS: no charts for {fid} ({ex})")
        with lock:
            short = next((x for x in co().flights if x["id"] == fid), None)
            top = old_money(rep) if old and short else 0
            if short and not rated:
                short["score"] = {k: rep["score"].get(k) for k in ("total", "seen")}
            try:
                f.write_text(json.dumps(rep), encoding="utf-8")
            except OSError as ex:
                print(f"ACARS: report {fid} not written ({ex})")
                return jsonify(rep)
            if top:                               # the lists left this charge out
                short["profit"] -= top
                row = next((h for h in co().e.history if h["day"] == rep["day"]), None)
                if row:
                    row["profit"] -= top
            if top or not rated:
                co().save()
        return jsonify(rep)

    def on_clock(rep: dict, blob: bytes) -> tuple[list[dict], list[dict]]:
        skips = rep["recorded"].get("skips")
        return tuple(tracker.without_skips(rows, skips) for rows in tracker.read_recording(blob))

    def rate(fid: str, rep: dict) -> dict:
        """The pilot score. It changes neither money nor reputation yet."""
        with lock:
            same = [x for x in co().flights if x["code"] == rep["code"] and x["source"] == "ACARS" and x["id"] != fid]
            seen = {k for x in same for k in (x.get("score") or {}).get("seen") or []}
            fleet = co().e.airframes
            spec = next((a.spec for a in fleet if a.name == rep["airframe"]), None) \
                or next((a.spec for a in fleet if a.code == rep["code"]), None)
        try:
            samples, frames = [], []
            if rep["source"] == "ACARS":
                samples, frames = on_clock(rep, (folder(fid) / "recording.jsonl.gz").read_bytes())
            s = score.score(samples, frames, rep, spec, rep["code"], bool(PROFILES[rep["code"]].get("payload_checked")), seen)
        except Exception as ex:                   # a report must open even when its score fails
            print(f"ACARS: no score for {fid} ({type(ex).__name__}: {ex})")
            s = {"version": score.rules()["version"], "none": "No score: the recording can't be read."}
        return dict(s, flight_no=1 + sum(x["id"] < fid for x in same))

    def old_money(rep: dict) -> int:
        """Money for a flight filed before reports kept it, read from the ledger.
        Returns the minimum-hire charge."""
        e, name = co().e, f"{rep['airframe']} {rep['o']}-{rep['d']} "
        rep["money"], led = None, [x for x in e.ledger if x["day"] == rep["day"]]
        i = next((k for k, x in enumerate(led) if x["kind"] == "hire" and x["note"].startswith(name)), None)
        if i is None:
            return 0
        m = {"hire": -led[i]["amount"], "fuel": 0, "fees": 0, "insurance": 0, "minimum_hire": 0}
        for x in led[i + 1:]:
            if x["kind"] == "hire" and "minimum hire" in x["note"]:
                m["minimum_hire"] = -x["amount"]
            if x["kind"] not in ("fuel", "fees", "insurance"):
                break
            m[x["kind"]] = -x["amount"]
        net = rep["profit"] + m["hire"] + m["fuel"] + m["fees"] + m["insurance"]
        m["revenue"] = net / (1 - e.p["company"]["sales_commission_pct"] / 100)
        m["commission"] = m["revenue"] - net
        rep["profit"] -= round(m["minimum_hire"])
        rep["money"] = dict({k: round(v) for k, v in m.items()}, profit=rep["profit"])
        rows = [h for h in e.history if h["day"] <= rep["day"]]
        if rows and rows[-1]["day"] == rep["day"]:
            was = rows[-2]["reputation"] if len(rows) > 1 else None
            rep["company"] = {"reputation": rows[-1]["reputation"], "equity": rows[-1]["equity"],
                              "reputation_change": None if was is None else round(rows[-1]["reputation"] - was, 1),
                              "pays_day": rep["day"] + e.p["company"]["receivable_days"] if net else None}
        return round(m["minimum_hire"])

    # ── the recorder ─────────────────────────────────────────────────────────
    def answer():
        fl = co().flight
        return jsonify({"flight": fl and {"id": fl["id"], "o": fl["o"], "d": fl["d"], "airframe": fl["airframe"],
                                              "released_at": fl["released_at"]},
                        "phase": fl and tracker.label(fl["track"]), "seq": fl and max(0, fl["seq"]),
                        "want_recording": bool(fl) and fl["track"]["phase"] == "in" and not fl["final"]})

    @app.get("/api/acars/flight")
    def acars_flight():
        with lock:
            heard(request.args.get("sim") == "1", request.args.get("title", ""))
            return answer()

    @app.post("/api/acars/live")
    def acars_live():
        body = request.get_json(force=True)
        with lock:
            fl = co().flight
            heard(body.get("sim", True), body.get("title", ""))
            if not fl or body.get("flight") != fl["id"]:
                return answer()
            try:
                seq = int(body["seq"])
                start = int(body.get("from", max(0, fl["seq"])))
                samples = [tracker.clean(x) if x else None for x in body["samples"][:500]]
            except (KeyError, TypeError, ValueError):
                return error("bad message")
            if seq <= fl["seq"]:                  # sent twice
                return answer()
            # The board restarted and only knows the last saved phase: take nothing
            # until the recorder, told by "seq", has sent the missing part again.
            if start > max(0, fl["seq"]):
                return answer()
            samples = samples[max(0, fl["seq"]) - start:]
            changed = False
            last = body["samples"][-1] if body["samples"] else None
            if isinstance(last, dict) and samples and samples[-1] and not tracker.in_menu(samples[-1]):
                w = last.get("w")                 # an old flight sent again isn't being flown now
                fl["heard_at"] = w if isinstance(w, (int, float)) and math.isfinite(w) else time.time()
                CONTACT["flown"] = min(time.time(), fl["heard_at"])
            for x in samples:
                if x:
                    changed |= tracker.feed(fl["track"], x)
                    trail(fl, x)
            first, fl["seq"] = fl["seq"] < 0, seq
            if changed or first:
                fl["final"] = False
                co().save()
            return answer()

    @app.post("/api/acars/recording")
    def acars_recording():
        """The full recording after parking: exact times and the landing."""
        if (request.content_length or 0) > MAX_UPLOAD:
            return error("the recording is too large", 413)
        blob, fid = request.get_data(), request.args.get("flight", "")
        with lock:
            fl = co().flight
            if not fl or fid != fl["id"]:
                return answer()
            dep, arr = fl["track"]["dep"], fl["track"]["arr"]
        try:                                      # outside the lock: it can take a few seconds
            samples, frames = tracker.read_recording(blob)
            tr = tracker.replay(samples, dep, arr)
            samples, frames = (tracker.without_skips(rows, tr.get("skips")) for rows in (samples, frames))
            touch = tracker.landing(frames, tr["times"].get("on"))
            path = tracker.thin_track([x for x in map(tracker.clean, samples)
                                       if x and not tracker.in_menu(x) and x["t"] >= tr["times"].get("out", 0)])
        except (ValueError, KeyError, TypeError) as ex:
            return error(f"the recording can't be used: {ex}")
        with lock:
            fl = co().flight
            if not fl or fid != fl["id"]:
                return answer()
            fl["final"], fl["landing"], fl["path"] = True, touch, path
            if tr["phase"] == "in":
                fl["track"] = tr
            else:
                tracker._flag(fl["track"], "the recording is incomplete; the live figures are used")
            co().save()
            try:
                folder(fid).mkdir(parents=True, exist_ok=True)
                (folder(fid) / "recording.jsonl.gz").write_bytes(blob)
            except OSError as ex:
                print(f"ACARS: recording {fid} not written ({ex})")
            return answer()
