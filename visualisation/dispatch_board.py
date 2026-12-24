"""dispatch_board.py — NWC dispatch board (todo 13.3), a local web app.

Shows the saved company (data/company/nwc_company.json, todo 13.2) on a map:
where every pool aircraft is parked, which airports have open cargo, the
charter pop-ups, and the best missions for this session. Start a session,
pick a mission (or build your own legs) and accept it: its cargo is frozen
and you fly it leg by leg, in this session or later ones. Each leg needs a
SimBrief plan and a release, and settles on its flight report: recorded by
ACARS or filed by hand (docs/acars_design.md, acars_api.py).

    python visualisation/dispatch_board.py              # http://127.0.0.1:8766
    python visualisation/dispatch_board.py --new --seed 7   # start a new company: asks
                                                            # before replacing a save
"""
from __future__ import annotations

import argparse
import os
import sys
import threading
import webbrowser
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "visualisation")]

from flask import Flask, jsonify, request, send_file  # noqa: E402

from src.economy.dispatch import board, custom_mission, mission_view, remote_runs, session_options  # noqa: E402
from src.economy.engine import Leg, Mission  # noqa: E402
from src.economy.engine import World  # noqa: E402
from src.economy.state import SAVE_FILE, Company  # noqa: E402
from src.acars import score  # noqa: E402
import acars_api  # noqa: E402

PAGE = Path(__file__).resolve().parent / "templates" / "dispatch_board.html"

app = Flask(__name__)
LOCK = threading.Lock()
STATE: dict = {"co": None, "options": {}, "options_day": None}


def co() -> Company:
    return STATE["co"]


def _remember(pairs) -> list[dict]:
    """Give each option an id the page can send back to fly it."""
    if STATE["options_day"] != (co().e.day, co().session_open):
        STATE["options"], STATE["options_day"] = {}, (co().e.day, co().session_open)
    out = []
    for m, d in pairs:
        oid = f"{co().e.day}-{len(STATE['options'])}"
        STATE["options"][oid] = m
        out.append(dict(d, id=oid))
    return out


def _error(msg: str, code: int = 400):
    return jsonify({"error": msg}), code


def _board() -> dict:
    """The board plus the accepted mission, if any."""
    return dict(board(co().e, co().session_open), mission=mission_view(co()), flights=co().flights[-100:])


@app.get("/")
def page():
    name = STATE.get("name", "NWC")
    if name == "NWC":
        return send_file(PAGE)
    import html
    text = PAGE.read_text(encoding="utf-8").replace(
        "NWC — dispatch board", f"{html.escape(name)} — dispatch board")
    return text, 200, {"Content-Type": "text/html; charset=utf-8"}


@app.get("/rules")
def rules_page():
    """Flying rules and pilot score, shown from data/pilot_rules.json."""
    return send_file(PAGE.with_name("pilot_rules.html"))


@app.get("/api/rules")
def api_rules():
    return jsonify(score.rules())


@app.get("/api/board")
def api_board():
    with LOCK:
        return jsonify(_board())


@app.get("/api/options")
def api_options():
    with LOCK:
        if co().mission:                         # one mission at a time
            return jsonify({"options": []})
        airframe = request.args.get("airframe") or None
        pairs = session_options(co().e, airframe) + ([] if airframe else remote_runs(co().e))
        return jsonify({"options": _remember(pairs)})


@app.post("/api/custom")
def api_custom():
    body = request.get_json(force=True)
    with LOCK:
        if co().mission:
            return _error("finish or abandon the mission you have accepted first")
        m, d, err = custom_mission(co().e, body.get("airframe", ""), [x.strip().upper() for x in body.get("dests", []) if x.strip()])
        if err:
            return _error(err)
        return jsonify({"option": _remember([(m, d)])[0]})


# ── SimBrief ────────────────────────────────────────────────────────────────
# With a Navigraph login the board asks SimBrief to generate each leg's plan
# and links the briefings. Without one it links SimBrief's dispatch form,
# pre-filled: press Generate there while signed in to SimBrief. Weights: see
# the notes in src/integrations/simbrief_client.py (raw kg, pax=0, manualpayload).
#
# The login: locally NAVIGRAPH_* in .env (scripts/_navigraph_device_auth.py).
# On Google Cloud (NWC_NAVIGRAPH_STORE=secretmanager) the board has its own
# login, made with "Sign in to Navigraph" on the page and kept in Secret
# Manager (src/integrations/navigraph_store.py). The refresh token never
# reaches the browser.
_NAVIGRAPH: dict = {"auth": None, "checked": False, "store": None, "client": None,
                    "pending": None, "error": ""}


def _navigraph_auth():
    """One NavigraphAuth per process: Navigraph rotates the refresh token on
    every use, so a fresh object built from the (cached) settings would reuse
    a spent token after the first refresh."""
    if not _NAVIGRAPH["checked"]:
        _NAVIGRAPH["checked"] = True
        try:
            from src.integrations.navigraph_auth import NavigraphAuth
            from src.integrations.navigraph_store import SecretManagerStore
            store = SecretManagerStore.from_env()
            if store:                              # Google Cloud: Secret Manager
                _NAVIGRAPH["store"] = store
                _NAVIGRAPH["client"] = store.client()
                _NAVIGRAPH["error"] = ""
                token = store.token() if _NAVIGRAPH["client"] else None
                if token:
                    _NAVIGRAPH["auth"] = NavigraphAuth(*_NAVIGRAPH["client"], token, on_rotate=store.save_token)
            else:
                from src.config.secrets import secrets
                if secrets.NAVIGRAPH_CLIENT_ID and secrets.NAVIGRAPH_REFRESH_TOKEN:
                    _NAVIGRAPH["auth"] = NavigraphAuth.from_secrets()
        except Exception as ex:  # no settings at all: form mode
            print(f"SimBrief: no Navigraph login ({ex.__class__.__name__}: {ex}); using the dispatch form")
            if _NAVIGRAPH["store"]:                # Secret Manager trouble: show it, try again next time
                _NAVIGRAPH["checked"], _NAVIGRAPH["error"] = False, str(ex)
    return _NAVIGRAPH["auth"]


def _navigraph_lost(ex: Exception) -> None:
    """Navigraph refused the login (expired or revoked): forget it, so the
    cloud board offers the sign-in again. SimBrief refusing a plan isn't that."""
    if "SimBrief" in str(ex) and "401" not in str(ex):
        return
    if "invalid_grant" in str(ex) or "400" in str(ex) or "401" in str(ex):
        _NAVIGRAPH["auth"] = None


def _navigraph_status() -> dict:
    _navigraph_auth()
    pend = _NAVIGRAPH["pending"]
    return {"cloud": _NAVIGRAPH["store"] is not None,
            "configured": _NAVIGRAPH["client"] is not None if _NAVIGRAPH["store"] else None,
            "signed_in": _NAVIGRAPH["auth"] is not None,
            "pending": {"url": pend["url"], "user_code": pend["user_code"]} if pend else None,
            "error": _NAVIGRAPH["error"]}


@app.get("/api/navigraph")
def api_navigraph():
    with LOCK:
        return jsonify(_navigraph_status())


@app.post("/api/navigraph/start")
def api_navigraph_start():
    """Start the device sign-in: the page shows Navigraph's link and code."""
    from src.integrations.navigraph_auth import start_device_flow
    with LOCK:
        _navigraph_auth()
        if not _NAVIGRAPH["store"]:
            return _error("sign in locally with scripts/_navigraph_device_auth.py")
        if not _NAVIGRAPH["client"]:
            try:
                _NAVIGRAPH["client"] = _NAVIGRAPH["store"].client()   # added since the board started?
            except Exception as ex:
                return _error(f"Secret Manager: {ex}")
            if not _NAVIGRAPH["client"]:
                return _error("add the Navigraph client ID and secret to Secret Manager first (infra/gcp/README.md)")
        try:
            _NAVIGRAPH["pending"] = start_device_flow(*_NAVIGRAPH["client"])
        except Exception as ex:
            return _error(f"Navigraph: {ex}")
        _NAVIGRAPH["error"] = ""
        return jsonify(_navigraph_status())


@app.post("/api/navigraph/poll")
def api_navigraph_poll():
    """Check once whether the sign-in was approved; store the token if so."""
    from src.integrations.navigraph_auth import NavigraphAuth, poll_device_flow
    with LOCK:
        pend, store = _NAVIGRAPH["pending"], _NAVIGRAPH["store"]
        if not pend or not store:
            return jsonify(_navigraph_status())
        try:
            tok = poll_device_flow(*_NAVIGRAPH["client"], pend)
        except Exception as ex:
            _NAVIGRAPH["pending"], _NAVIGRAPH["error"] = None, str(ex)
            return jsonify(_navigraph_status())
        if tok:
            try:
                store.save_token(tok["refresh_token"])
            except Exception as ex:              # signed in, but only until the board stops
                _NAVIGRAPH["error"] = f"the login could not be saved: {ex}"
                print(f"Navigraph: {_NAVIGRAPH['error']}")
            _NAVIGRAPH["auth"] = NavigraphAuth(*_NAVIGRAPH["client"], tok["refresh_token"],
                                               on_rotate=store.save_token)
            _NAVIGRAPH["pending"] = None
        return jsonify(_navigraph_status())


def _simbrief_legs(m) -> list[dict]:
    """Per-leg SimBrief request data for a mission (cargo kg, IDs)."""
    from src.integrations.simbrief_client import route_ids
    airport_ids = {icao: a.get("airport_id") for icao, a in co().e.w.airports.items()}
    out = []
    for leg in m.legs:
        sb, ids = route_ids(leg.o, leg.d, m.airframe.spec, airport_ids)
        out.append({"o": leg.o, "d": leg.d, "cargo_kg": int(round(leg.payload_kg)),
                    "sb": sb, "ids": ids})
    return out


@app.post("/api/simbrief")
def api_simbrief():
    from src.integrations.simbrief_client import dispatch_url_for, generate_plan_for
    body = request.get_json(force=True)
    with LOCK:                                   # read the mission, then let go:
        if body.get("active"):                   # SimBrief can take a while
            ms = co().mission
            if not ms:
                return _error("no accepted mission")
            af = next(a for a in co().e.airframes if a.name == ms["airframe"])
            m = Mission(af, [Leg(x["o"], x["d"], x["jobs"], x["payload_kg"])
                             for x in ms["legs"] if x["flown_day"] is None])
        else:
            m = STATE["options"].get(body.get("id", ""))
        if m is None:
            return _error("this option is out of date; refresh the options")
        try:
            legs = _simbrief_legs(m)
        except ValueError as ex:
            return _error(str(ex))

    auth = None if body.get("mode") == "form" else _navigraph_auth()
    mode, note, out = ("generated" if auth else "form"), "", []
    for leg in legs:
        common = {"o": leg["o"], "d": leg["d"], "cargo_kg": leg["cargo_kg"],
                  "callsign": leg["ids"]["callsign"], "static_id": leg["ids"]["static_id"]}
        if mode == "generated":
            try:
                url, _ = generate_plan_for(leg["o"], leg["d"], leg["sb"], leg["ids"], leg["cargo_kg"], auth)
                out.append({**common, "url": url, "mode": "generated"})
                continue
            except Exception as ex:              # fall back to the form for this and later legs
                _navigraph_lost(ex)
                mode, note = "form", f"SimBrief generate failed ({ex}); use the pre-filled forms instead."
        url, _ = dispatch_url_for(leg["o"], leg["d"], leg["sb"], leg["ids"], leg["cargo_kg"])
        out.append({**common, "url": url, "mode": "form"})
    return jsonify({"airframe": m.airframe.name, "legs": out, "note": note})


@app.post("/api/session/start")
def api_start():
    with LOCK:
        try:
            co().start_session()
        except RuntimeError as ex:
            return _error(str(ex))
        return jsonify(_board())


@app.post("/api/accept")
def api_accept():
    """Accept a mission: hire the aircraft, freeze its cargo; fly it leg by leg."""
    body = request.get_json(force=True)
    with LOCK:
        m = STATE["options"].get(body.get("id", ""))
        if m is None or STATE["options_day"] != (co().e.day, co().session_open):
            return _error("this option is out of date; refresh the options")
        try:
            co().accept(m)
        except (RuntimeError, ValueError) as ex:
            return _error(str(ex))
        STATE["options"] = {}
        return jsonify(_board())


@app.post("/api/session/end")
def api_end():
    with LOCK:
        try:
            co().end_session()
        except RuntimeError as ex:
            return _error(str(ex))
        return jsonify(_board())


@app.post("/api/abandon")
def api_abandon():
    with LOCK:
        try:
            co().abandon()
        except RuntimeError as ex:
            return _error(str(ex))
        STATE["options"] = {}
        return jsonify(_board())


@app.post("/api/skip")
def api_skip():
    with LOCK:
        try:
            co().skip()
        except RuntimeError as ex:
            return _error(str(ex))
        return jsonify(_board())


acars_api.register(app, co, LOCK, _board, _error, _navigraph_auth, _navigraph_lost, _simbrief_legs)


def confirm_replace(save: Path, world, yes: bool) -> bool:
    """Warn that --new will replace the company in `save`; True only if confirmed."""
    from src.economy.state import replaced_backup
    try:
        old = Company.load(save, world=world).e
        what = (f"company day {old.day}, cash ${old.cash:,.0f}, equity ${old.equity:,.0f}, "
                f"{len(old.history)} session(s) played")
    except Exception as ex:                     # unreadable save: still ask
        what = f"could not be read ({ex.__class__.__name__})"
    rb = replaced_backup(save)
    print(f"\nWARNING: {save} already holds a company ({what}).")
    print(f"A new company will replace it. The old one is kept as {rb.name}"
          + (f", overwriting the company kept there now." if rb.exists() else "."))
    if yes:
        return True
    if not sys.stdin or not sys.stdin.isatty():
        print("No terminal to confirm in: run it in a terminal, or add --yes to replace it.")
        return False
    try:
        return input("Type yes to replace it: ").strip().lower() == "yes"
    except EOFError:
        return False


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8766)))
    ap.add_argument("--host", default="127.0.0.1", help="0.0.0.0 inside a container")
    ap.add_argument("--save", type=Path, default=SAVE_FILE, help="company save file")
    ap.add_argument("--new", action="store_true",
                    help="start a new company; asks before replacing an existing save (kept as .replaced.bak)")
    ap.add_argument("--yes", action="store_true", help="with --new: replace an existing save without asking")
    ap.add_argument("--seed", type=int, default=0, help="random seed for a new company")
    ap.add_argument("--difficulty", default="normal", choices=["easy", "normal", "hard"],
                    help="new company only: market share 20 %% (easy), 15 %% (normal) or 12 %% (hard)")
    ap.add_argument("--start", default="2027-01-04", help="first company date for a new company")
    ap.add_argument("--open", action="store_true", help="open the board in the default browser")
    ap.add_argument("--name", default="NWC", help='name in the page title, e.g. NWC_Test for a test company')
    args = ap.parse_args()
    STATE["name"] = args.name

    world = World()
    if args.new and args.save.exists() and not confirm_replace(args.save, world, args.yes):
        print("Cancelled: nothing changed.")
        sys.exit(1)
    if args.new or not args.save.exists():
        STATE["co"] = Company.new(seed=args.seed, start=date.fromisoformat(args.start), path=args.save,
                                  world=world, difficulty=args.difficulty)
        print(f"New company ({args.difficulty}, market share {co().e.share_base:.0%}) saved to {args.save}")
    else:
        STATE["co"] = Company.load(args.save, world=world)
        print(f"Loaded {args.save} (company day {co().e.day})")
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Dispatch board: {url}")
    if args.open:
        webbrowser.open(url)
    app.run(host=args.host, port=args.port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
