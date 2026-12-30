"""Company economy engine (docs/economy_design.md).

One company day passes per flying session.  Each session NWC hires ONE
aircraft from the partner pool (ad-hoc ACMI: aircraft, crew, maintenance,
insurance), flies up to a few legs with it, and pays fuel, landing, handling
and air-traffic charges itself.  Customers pay later (receivables), the
company carries daily overhead, and runs on its own cash plus a credit line.
Pool aircraft stay where NWC last parked them.

The engine is deterministic for a given seed and has no I/O besides reading
data/*.json, so it can run inside a simulation or behind a real game loop.
"""
from __future__ import annotations

import json
import math
import random
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from src.tools.cargo_job_tool import (
    EXPIRY_HOURS, SURGE_PROB, calculate_revenue, generate_single_job, _generate_surge_job,
)
from src.tools.contracts import contract_leg, load_contracts
from src.tools.flight_calculator import CRUISE_SPEED_KT, _DEFAULT_CRUISE_SPEED_KT, haversine_nm
from src.tools.operating_costs import (
    _calculate_atc_charges, _calculate_handling_fee, _calculate_landing_fee,
)
from src.tools.payload_range import route_capability
from src.tools.routes import allowed_types, load_routes, route_pairs

ROOT = Path(__file__).resolve().parents[2]
JET_FUEL_TAXI_HRS = 0.5          # block time = air time + 0.5 h (as calculate_total_profit)


def load_params(path: Optional[Path] = None) -> dict:
    return json.loads((path or ROOT / "data" / "economy.json").read_text(encoding="utf-8"))


# ── World data ────────────────────────────────────────────────────────────────

@dataclass
class Airframe:
    name: str
    code: str                     # Newsky code: B772F, MD11F, B738F, RJ1HQT
    spec: dict                    # fleet.json entry (weights, range, burn …)
    location: str
    bh_since_check: float = 0.0
    available_day: int = 0        # first company day it can be hired again

    @property
    def icao(self) -> str:
        return self.spec["airframe_icao"]


@dataclass
class Leg:
    o: str
    d: str
    jobs: list = field(default_factory=list)   # job dicts carried
    payload_kg: float = 0.0
    revenue: float = 0.0                         # before market index
    charter: Optional[dict] = None


@dataclass
class Mission:
    airframe: Airframe
    legs: list
    kind: str = "cargo"           # cargo | charter
    charter: Optional[dict] = None


@dataclass
class Result:
    revenue: float
    hire: float
    fuel: float
    fees: float
    insurance: float
    commission: float
    block_hours: float
    ferry_hours: float
    payload_kg: float
    capacity_kg: float

    @property
    def cash_cost(self) -> float:   # paid on the day
        return self.hire + self.fuel + self.fees + self.insurance

    @property
    def profit(self) -> float:
        return self.revenue - self.commission - self.cash_cost


class World:
    """Static network data plus cached per-leg physics and fees."""

    def __init__(self):
        self.airports = {a["icao"]: a for a in json.loads(
            (ROOT / "data/airports.json").read_text(encoding="utf-8"))["airports"]}
        self.fleet = [a for a in json.loads(
            (ROOT / "data/fleet.json").read_text(encoding="utf-8"))["fleet"] if a.get("status") == "active"]
        self.pairs = route_pairs(load_routes())
        self.routes_from: dict[str, list[str]] = {}
        for o, d in self.pairs:
            self.routes_from.setdefault(o, []).append(d)
        self.spec_by_code = {}
        for a in self.fleet:
            self.spec_by_code.setdefault(a["newsky_code"], a)
        self._cap: dict = {}
        self._static: dict = {}

    def nm(self, o: str, d: str) -> float:
        a, b = self.airports[o], self.airports[d]
        return haversine_nm(a["lat"], a["lon"], b["lat"], b["lon"])

    def allowed(self, code: str, o: str, d: str) -> bool:
        p = self.pairs.get((o, d))
        return bool(p) and code in allowed_types(p["airframes"])

    def capacity(self, code: str, o: str, d: str, when: date) -> tuple[float, str]:
        """(max payload kg, status) for this type on o→d in the month of `when`."""
        c = self.capacity_info(code, o, d, when)
        return float(c.get("max_payload_kg") or 0), c["status"]

    def capacity_info(self, code: str, o: str, d: str, when: date) -> dict:
        """route_capability for this type on o→d in the month of `when`, cached;
        includes limited_by, the limit that caps the payload."""
        key = (code, o, d, when.month)
        if key not in self._cap:
            spec = self.spec_by_code[code]
            self._cap[key] = route_capability(spec, self.nm(o, d), self.airports[o], self.airports[d],
                                              datetime(when.year, when.month, 15))
        return self._cap[key]

    def hold(self, code: str) -> float:
        """Usable hold volume of this type, m³."""
        return float(self.spec_by_code[code].get("max_cargo_volume_m3") or math.inf)

    def leg_static(self, code: str, o: str, d: str) -> dict:
        """Block hours, fuel kg-price base and payload-independent fees."""
        key = (code, o, d)
        if key not in self._static:
            spec = self.spec_by_code[code]
            nm = self.nm(o, d)
            speed = CRUISE_SPEED_KT.get(spec["airframe_icao"], _DEFAULT_CRUISE_SPEED_KT)
            bh = nm / speed + JET_FUEL_TAXI_HRS
            ao, ad = self.airports[o], self.airports[d]
            from src.tools.operating_costs import MTOW_TONNES
            mtow_t = spec.get("mtow_kg", 0) / 1000 or MTOW_TONNES.get(spec["airframe_icao"], 50)
            self._static[key] = {
                "nm": nm, "bh": bh,
                "fuel_kg": spec["fuel_burn_kg_hr"] * bh,
                "fuel_price": float(ao.get("fuel_price_usd_per_kg") or 0.8),
                "landing": _calculate_landing_fee(ad, spec["airframe_icao"]),
                "atc": _calculate_atc_charges(nm, ao, ad, mtow_t),
            }
        return self._static[key]


# ── Company state and day loop ────────────────────────────────────────────────

def volume(jobs: list[dict]) -> float:
    """m³ the jobs take in the hold."""
    return sum(j.get("volume_m3") or 0.0 for j in jobs)


def _best_whole(jobs: list[dict], cap: float, hold: float = math.inf) -> list[dict]:
    """The jobs that pay most together without exceeding cap kg or hold m³, none of them split."""
    jobs = [j for j in jobs if j["weight_kg"] <= cap and volume([j]) <= hold]
    if len(jobs) <= 12:
        best, best_rev = [], 0.0
        for mask in range(1, 1 << len(jobs)):
            w = v = rev = 0.0
            for i, j in enumerate(jobs):
                if mask >> i & 1:
                    w += j["weight_kg"]
                    v += j.get("volume_m3") or 0.0
                    rev += j["revenue_usd"]
            if w <= cap and v <= hold and rev > best_rev:
                best, best_rev = [j for i, j in enumerate(jobs) if mask >> i & 1], rev
        return best
    out, w, v = [], 0.0, 0.0
    for j in sorted(jobs, key=lambda j: j["revenue_usd"] / max(j["weight_kg"], 1), reverse=True):
        if w + j["weight_kg"] <= cap and v + volume([j]) <= hold:
            out.append(j)
            w += j["weight_kg"]
            v += volume([j])
    return out


# Splitting (economy.json market.split): a shipment may be spread over several
# flights, except types that travel whole. The piece keeps the shipment's job_id
# and remembers its full weight (whole_kg). A rush shipment earns its premium
# only when all of it goes on one flight; its pieces pay the normal rate.
RUSH_JITTER = 2.0                                # surge jobs pay 2-3x; ordinary ones stay below


def is_rush(job: dict) -> bool:
    return job.get("rate_jitter", 1.0) >= RUSH_JITTER


def split_job(job: dict, kg: float) -> tuple[dict, dict]:
    """(piece of kg, what is left) of a shipment."""
    per_kg = job["revenue_usd"] / job["weight_kg"] / (job["rate_jitter"] if is_rush(job) else 1.0)
    whole = dict(job, whole_kg=job.get("whole_kg", job["weight_kg"]))
    if is_rush(job):
        whole.update(rate_jitter=1.0, was_rush=True)

    def piece(w: float) -> dict:
        out = dict(whole, weight_kg=w, revenue_usd=per_kg * w)
        if job.get("volume_m3"):
            out["volume_m3"] = round(job["volume_m3"] * w / job["weight_kg"], 2)
        return out
    return piece(kg), piece(job["weight_kg"] - kg)


def job_share(job: dict) -> float:
    """1 for a whole shipment, the fraction delivered for a piece of one."""
    return job["weight_kg"] / job.get("whole_kg", job["weight_kg"])


def remove_jobs(market: list[dict], loaded: list[dict]) -> list[dict]:
    """The market without the loaded jobs; what is left of a split one stays."""
    out = list(market)
    for x in loaded:
        i = next((i for i, j in enumerate(out) if j["job_id"] == x["job_id"]), None)
        if i is None:
            continue
        j = out.pop(i)
        if j["weight_kg"] - x["weight_kg"] >= 1:
            out.insert(i, split_job(j, x["weight_kg"])[1])
    return out


def return_job(market: list[dict], job: dict) -> None:
    """Put a job back on the market, joined with the rest of its shipment if that is still there."""
    j = next((j for j in market if j["job_id"] == job["job_id"]), None)
    if j is None:
        market.append(job)
        return
    for k in ("weight_kg", "revenue_usd", "volume_m3"):
        if k in j and k in job:
            j[k] += job[k]
    j["expire_day"] = max(j["expire_day"], job["expire_day"])


def _best_load(jobs: list[dict], cap: float, split: Optional[dict] = None, hold: float = math.inf) -> list[dict]:
    """The load that pays most within cap kg and hold m³, whichever fills first,
    cutting shipments into pieces where that helps. split: economy.json market.split
    (None: shipments travel whole)."""
    if cap <= 0:
        return []
    tight = volume(jobs) > hold                      # the hold may fill before the weight limit
    if not tight and sum(j["weight_kg"] for j in jobs) <= cap:
        return list(jobs)
    best = _best_whole(jobs, cap, hold)
    if not split:
        return best
    best_rev = sum(j["revenue_usd"] for j in best)
    least = split["min_piece_kg"]

    def rate(j: dict, mix: float) -> float:
        """Pay per share of the aircraft used: by weight (mix 0), volume (1) or in between."""
        return j["revenue_usd"] / max((1 - mix) * j["weight_kg"] / cap + mix * volume([j]) / hold, 1e-9)

    # Dense cargo leaves space and light cargo leaves weight, so when space is short
    # several orders are tried, from best pay per kg to best pay per m³.
    mixes = (0.0, 0.25, 0.5, 0.75, 1.0) if tight else (0.0,)
    can_split = [j for j in jobs if j["cargo_type"] not in split["whole_types"]]
    # outsize and rush loads are tried whole, in every combination; the rest of
    # the room is filled best rate first, cutting shipments where needed
    whole = sorted((j for j in jobs if j["weight_kg"] <= cap and volume([j]) <= hold
                    and (is_rush(j) or j["cargo_type"] in split["whole_types"])),
                   key=lambda j: rate(j, mixes[len(mixes) // 2]), reverse=True)[:8]
    normal = [(split_job(j, j["weight_kg"])[0] if is_rush(j) else j, j) for j in can_split]
    orders = [sorted(normal, key=lambda t: rate(t[0], mix), reverse=True) for mix in mixes]
    for mask in range(1 << len(whole)):
        chosen = [j for i, j in enumerate(whole) if mask >> i & 1]
        kg_free, m3_free = cap - sum(j["weight_kg"] for j in chosen), hold - volume(chosen)
        if kg_free < 0 or m3_free < 0:
            continue
        for order in orders:
            load, room, space = list(chosen), kg_free, m3_free
            for piece, j in order:
                if any(j is x for x in chosen):
                    continue
                v = volume([j])
                if j["weight_kg"] > room or v > space:
                    fits = min(room, (space - 0.01) * j["weight_kg"] / v if v else room)    # 0.01: volumes are rounded
                    kg = math.floor(min(fits, j["weight_kg"] - least))   # no crumbs, on board or left behind
                    if kg < least:
                        continue
                    piece = split_job(j, kg)[0]
                load.append(piece)
                room -= piece["weight_kg"]
                space -= volume([piece])
            rev = sum(j["revenue_usd"] for j in load)
            if rev > best_rev + 0.01:
                best, best_rev = load, rev
    return best


class Economy:
    def __init__(self, params: dict, world: World, seed: int = 0,
                 start: date = date(2027, 1, 4), warm_up: bool = True,
                 share_base: Optional[float] = None):
        self.p, self.w = params, world
        self.seed = seed
        random.seed(seed)                       # job generators use the module RNG
        self.rng = random.Random(seed + 7919)
        c = params["company"]
        self.day = 0
        self.start = start
        self.cash = float(c["start_capital_usd"])
        self.receivables: list[tuple[int, float, float]] = []   # (due day, gross, commission)
        self.reputation = float(params["reputation"]["start"])
        self.market = float(params["market"]["index_start"])
        # NWC's share of the network's cargo at reputation 50: the start-up difficulty
        self.share_base = float(params["market"]["share_base"] if share_base is None else share_base)
        self.fuel_index = 1.0
        self.jobs: dict[tuple[str, str], list[dict]] = {}
        self.charters: list[dict] = []
        self.bankrupt_day: Optional[int] = None
        self.airframes = [Airframe(a["name"], a["newsky_code"], a, a["station_icao"]) for a in world.fleet]
        self.ledger: list[dict] = []
        self.history: list[dict] = []
        self.totals = {k: 0.0 for k in ("revenue", "hire", "fuel", "fees", "insurance", "commission",
                                        "overhead", "interest", "block_hours", "ferry_hours",
                                        "payload_kg", "capacity_kg")}
        self.counts = {"sessions": 0, "legs": 0, "ferry_legs": 0, "charters_flown": 0,
                       "charters_offered": 0, "charters_missed": 0, "jobs": 0}
        if warm_up:
            self.warm_up_market()

    def warm_up_market(self) -> None:
        """Fill the cargo market before day 1, so a new company starts with a
        normal day's cargo rather than a single day's worth (the market takes
        about three days to fill). Cargo only: no money, reputation or charters."""
        n = int(self.p["market"].get("warmup_days", 0))
        for d in range(1 - n, 1):                # e.g. days -1 and 0
            self.day = d
            self._expire()
            self._generate_jobs()
            self._generate_urgent_express()
        self.day = 0

    # -- calendar --------------------------------------------------------------
    @property
    def today(self) -> date:
        return self.start + timedelta(days=self.day)

    def _dt(self) -> datetime:
        d = self.today
        return datetime(d.year, d.month, d.day, 12, tzinfo=timezone.utc)

    def _book(self, kind: str, amount: float, note: str = "") -> None:
        self.cash += amount
        self.ledger.append({"day": self.day, "kind": kind, "amount": round(amount, 2), "note": note})

    @property
    def market_share(self) -> float:
        m = self.p["market"]
        return min(0.95, self.share_base + m["share_per_reputation_point"] * (self.reputation - 50))

    @property
    def receivable_total(self) -> float:
        return sum(g - c for _, g, c in self.receivables)

    @property
    def equity(self) -> float:
        return self.cash + self.receivable_total

    # -- start of a company day -----------------------------------------------
    def start_day(self) -> None:
        self.day += 1
        c, m, r = self.p["company"], self.p["market"], self.p["reputation"]
        # customers pay what is due
        due = [x for x in self.receivables if x[0] <= self.day]
        self.receivables = [x for x in self.receivables if x[0] > self.day]
        for _, gross, comm in due:
            self._book("receipt", gross, "customer payment")
            self._book("commission", -comm, "sales commission")
            self.totals["commission"] += comm
        # daily overhead and interest on overdraft
        if c["overhead_usd_per_day"]:
            self._book("overhead", -c["overhead_usd_per_day"])
        self.totals["overhead"] += c["overhead_usd_per_day"]
        if self.cash < 0:
            interest = -self.cash * c["credit_interest_pa"] / 365
            self._book("interest", -interest)
            self.totals["interest"] += interest
        # market and fuel price indices: mean-reverting random walks
        self.market += (m["index_reversion_daily"] * (m.get("index_mean", 1.0) - self.market)
                        + self.rng.gauss(0, m["index_sigma_daily"]))
        self.market = min(m["index_max"], max(m["index_min"], self.market))
        self.fuel_index += m["fuel_reversion_daily"] * (1 - self.fuel_index) + self.rng.gauss(0, m["fuel_sigma_daily"])
        self.fuel_index = min(1.6, max(0.7, self.fuel_index))
        # reputation drifts back toward neutral
        self.reputation += r["decay_toward_50_per_day"] * (50 - self.reputation)
        self._expire()
        self._generate_jobs()
        self._generate_urgent_express()
        self._offer_charters()
        if self.cash < -c["credit_line_usd"]:
            self.bankrupt_day = self.day

    def _expire(self) -> None:
        for k in list(self.jobs):
            self.jobs[k] = [j for j in self.jobs[k] if j["expire_day"] >= self.day]
        live = []
        for ch in self.charters:
            if ch["expire_day"] >= self.day:
                live.append(ch)
            else:
                self.counts["charters_missed"] += 1      # no penalty: missing offers is normal
        self.charters = live

    def batches_per_day(self, o: str) -> float:
        """Average number of cargo batches NWC is offered at an airport each company
        day. The airport's real yearly tonnage sets it (and the weight of each
        shipment); the number of routes doesn't."""
        s, a = self.p["market"]["airport_size"], self.w.airports[o]
        size = max(s["min_kt"], (a.get("annual_cargo_tonnes") or 0) / 1000) / s["ref_kt"]
        home = s["home_factor"] if a.get("node_role") == "hub" else 1
        return s["batches_per_day"] * size ** s["exponent"] * home * self.market_share / self.p["market"]["share_base"]

    def _generate_jobs(self) -> None:
        """One company day's new cargo at every airport."""
        # Consolidation: NWC wins a route's business as a block of shipments (a
        # forwarder's consolidation), not one stray parcel at a time. Block size
        # 1..2k-1, mean k.
        block = max(1, int(self.p["market"].get("consolidation", 1)))
        frac, dt = self.p["market"]["generation_fraction_per_day"], self._dt()
        for o, dests in self.w.routes_from.items():
            origin = self.w.airports[o]
            per_kg = [d for d in dests if not contract_leg(o, d)]
            if not per_kg:
                continue
            rate = self.batches_per_day(o)
            for _ in range(int(rate) + (random.random() < rate % 1)):
                d = random.choice(per_kg)
                for _ in range(random.randint(1, 2 * block - 1)):
                    self._add_job(generate_single_job(origin, self.w.airports[d], dt), o, d)
            if random.random() < SURGE_PROB.get(origin.get("node_role", "focus_city"), 0) * frac:
                d = random.choice(per_kg)
                self._add_job(_generate_surge_job(origin, self.w.airports[d], dt), o, d)

    def _generate_urgent_express(self) -> None:
        """Small urgent express loads on short routes, at a premium: work for
        the RJ100 (any type allowed on the route may carry them)."""
        u = self.p["market"].get("urgent_express")
        if not u:
            return
        chance = u["prob_per_route_day"] * self.market_share / self.p["market"]["share_base"]
        for spoke in u["spokes"]:
            for o, d in ((u["hub"], spoke), (spoke, u["hub"])):
                if (o, d) not in self.w.pairs or random.random() >= chance:
                    continue
                a, b = self.w.airports[o], self.w.airports[d]
                for _ in range(random.randint(*u["shipments"])):
                    kg = round(random.uniform(*u["weight_kg"]))
                    self._add_job({
                        "job_id": str(uuid.uuid4()), "cargo_type": "express_courier",
                        "weight_kg": kg, "volume_m3": round(kg / random.uniform(60, 120), 2),
                        "revenue_usd": u["rate_multiplier"] * calculate_revenue(
                            kg, self.w.nm(o, d), "express_courier", a.get("cargo_demand_index") or 50,
                            origin_country=a.get("country_code"), dest_country=b.get("country_code")),
                    }, o, d)

    def _add_job(self, job: Optional[dict], o: str, d: str) -> None:
        if not job:
            return
        job["revenue_usd"] *= self.p["market"].get("rate_factor", 1.0)   # tuning: overall rate level
        hours = EXPIRY_HOURS.get(job["cargo_type"], 48)
        job["expire_day"] = self.day + max(0, math.ceil(hours / 24) - 1)
        self.jobs.setdefault((o, d), []).append(job)

    def _offer_charters(self) -> None:
        offers = self.p["charters"]["offers"]
        contracts = {c["id"]: c for c in load_contracts()}
        for cid, cfg in offers.items():
            if any(ch["contract_id"] == cid for ch in self.charters):
                continue
            rep_factor = 0.5 + self.reputation / 100          # 0.5× … 1.5×
            if self.rng.random() >= cfg["prob_per_day"] * rep_factor:
                continue
            a, b = self.rng.choice(cfg["round_trips"])
            c = contracts[cid]
            ch = self._price_charter(c, cfg, [(a, b), (b, a)])
            if ch:
                self.charters.append(ch)
                self.counts["charters_offered"] += 1

    def _price_charter(self, contract: dict, cfg: dict, legs: list) -> Optional[dict]:
        """Quote = expected cost with positioning from the nearest eligible aircraft, plus margin."""
        best = None
        for af in self.available():
            if af.code not in contract["aircraft_types"]:
                continue
            if not all(self.w.allowed(af.code, o, d) for o, d in legs):
                continue
            ferry = [] if af.location == legs[0][0] else [Leg(af.location, legs[0][0])]
            cargo = []
            for o, d in legs:
                cap, _ = self.w.capacity(af.code, o, d, self.today)
                leg_def = next(l for l in contract["legs"] if l["dep"] == o and l["arr"] == d)
                lo, hi = leg_def.get("load_factor", [0.6, 0.9])
                cargo.append(Leg(o, d, payload_kg=round(cap * (lo + hi) / 2)))
            res = self.evaluate(Mission(af, ferry + cargo))
            if res and (best is None or res.cash_cost < best[0]):
                best = (res.cash_cost, af)
        if not best:
            return None
        margin = cfg["margin_pct"] / 100
        comm = self.p["company"]["sales_commission_pct"] / 100
        price = best[0] * (1 + margin) / (1 - comm)
        return {"contract_id": contract["id"], "customer": contract["customer"], "legs": legs,
                "types": contract["aircraft_types"], "price": round(price),
                "offered_day": self.day, "expire_day": self.day + self.p["charters"]["valid_days"] - 1}

    # -- missions ----------------------------------------------------------------
    def available(self) -> list[Airframe]:
        return [a for a in self.airframes if a.available_day <= self.day]

    def fill_leg(self, code: str, o: str, d: str, taken=()) -> Leg:
        """Load the cargo that pays most within the weight and volume limits. taken: jobs already
        loaded on earlier legs of the same mission."""
        cap, _ = self.w.capacity(code, o, d, self.today)
        leg = Leg(o, d)
        jobs = remove_jobs(self.jobs.get((o, d), []), taken)
        for j in _best_load(jobs, cap, self.p["market"].get("split"), self.w.hold(code)):
            leg.jobs.append(j)
            leg.payload_kg += j["weight_kg"]
            leg.revenue += j["revenue_usd"]
        return leg

    def evaluate(self, m: Mission, per_leg_cap: bool = False) -> Optional[Result]:
        """Money for a mission, or None if it breaks a physical or session limit.

        The session block-hour cap applies to the whole mission (one session,
        as the simulated players fly), or with per_leg_cap to each leg: the
        dispatch board's missions may be flown over several sessions."""
        af, hp, cp = m.airframe, self.p["hire"]["types"][m.airframe.code], self.p["company"]
        bh = ferry = fuel = fees = payload = capacity = revenue = 0.0
        for leg in m.legs:
            cap, status = self.w.capacity(af.code, leg.o, leg.d, self.today)
            if status in ("out_of_range", "unknown") or leg.payload_kg > cap:
                return None
            if leg.payload_kg > 0 and not self.w.allowed(af.code, leg.o, leg.d):
                return None                     # revenue legs must be scheduled for the type
            s = self.w.leg_static(af.code, leg.o, leg.d)
            bh += s["bh"]
            fuel += s["fuel_kg"] * s["fuel_price"] * self.fuel_index
            fees += s["landing"] + s["atc"] + _calculate_handling_fee(
                self.w.airports[leg.o], self.w.airports[leg.d], af.icao, leg.payload_kg)
            if per_leg_cap and s["bh"] > self.p["session"]["max_block_hours"]:
                return None
            payload += leg.payload_kg
            capacity += cap
            revenue += leg.revenue * self.market
            if leg.payload_kg == 0:
                ferry += s["bh"]
        if (not per_leg_cap and bh > self.p["session"]["max_block_hours"]) or len(m.legs) > self.p["session"]["max_legs"]:
            return None
        if m.charter:
            revenue = m.charter["price"]
        hire = hp["usd_per_bh"] * max(bh, hp["min_bh"]) * (1 - self.p["hire"]["captain_discount_pct"] / 100)
        insurance = revenue * cp["cargo_insurance_pct_of_revenue"] / 100
        commission = revenue * cp["sales_commission_pct"] / 100
        return Result(revenue, hire, fuel, fees, insurance, commission, bh, ferry, payload, capacity)

    def affordable(self, res: Result) -> bool:
        """The bank lends up to the credit line, less a small reserve: a flight
        may not leave too little for the days until customers pay."""
        c = self.p["company"]
        reserve = c.get("cash_reserve_usd", 0)
        return self.cash - res.cash_cost >= -c["credit_line_usd"] + reserve

    def fly(self, m: Mission) -> Result:
        res = self.evaluate(m)
        assert res is not None and self.affordable(res)
        af = m.airframe
        self._book("hire", -res.hire, f"{af.name} {res.block_hours:.1f} BH")
        self._book("fuel", -res.fuel)
        self._book("fees", -res.fees)
        self._book("insurance", -res.insurance)
        self.receivables.append((self.day + self.p["company"]["receivable_days"], res.revenue, res.commission))
        for leg in m.legs:
            if leg.jobs:
                self.jobs[(leg.o, leg.d)] = remove_jobs(self.jobs[(leg.o, leg.d)], leg.jobs)
            n = sum(map(job_share, leg.jobs))
            self.counts["jobs"] += n
            self.reputation += self.p["reputation"]["per_job_delivered"] * n
            self.counts["legs"] += 1
            self.counts["ferry_legs"] += leg.payload_kg == 0 and not m.charter
        if m.charter:
            self.charters.remove(m.charter)
            self.counts["charters_flown"] += 1
            self.reputation += self.p["reputation"]["per_charter_flown"]
        af.location = m.legs[-1].d
        af.bh_since_check += res.block_hours
        mp = self.p["maintenance"]
        if af.bh_since_check >= mp["check_every_bh"][af.code]:
            af.bh_since_check = 0
            af.available_day = self.day + 1 + mp["downtime_days"]
        for k in ("revenue", "hire", "fuel", "fees", "insurance", "block_hours", "ferry_hours",
                  "payload_kg", "capacity_kg"):
            self.totals[k] += getattr(res, k)
        return res

    # -- one leg at a time (dispatch board missions flown over several sessions) --
    def leg_result(self, af: Airframe, leg: Leg, revenue: float, actual: Optional[dict] = None) -> Result:
        """Money for one leg of an accepted mission; revenue was locked when it was accepted.
        actual (SimBrief's plan, or the flight flown) replaces the board's estimates:
        block_hours, fuel_kg, payload_kg (carried) and diverted."""
        cp, a = self.p["company"], actual or {}
        cap, _ = self.w.capacity(af.code, leg.o, leg.d, self.today)
        s = self.w.leg_static(af.code, leg.o, leg.d)
        bh, fuel_kg = a.get("block_hours", s["bh"]), a.get("fuel_kg", s["fuel_kg"])
        payload = min(a.get("payload_kg", leg.payload_kg), leg.payload_kg)
        if leg.payload_kg:
            revenue *= payload / leg.payload_kg
        rate = self.p["hire"]["types"][af.code]["usd_per_bh"] * (1 - self.p["hire"]["captain_discount_pct"] / 100)
        fees = s["landing"] + s["atc"] + _calculate_handling_fee(
            self.w.airports[leg.o], self.w.airports[leg.d], af.icao, payload)
        if a.get("diverted"):
            revenue *= 1 - self.p["acars"]["diversion_revenue_cut_pct"] / 100
            fees += self.p["acars"]["diversion_fee_block_hours"] * rate
        return Result(revenue, rate * bh, fuel_kg * s["fuel_price"] * self.fuel_index, fees,
                      revenue * cp["cargo_insurance_pct_of_revenue"] / 100,
                      revenue * cp["sales_commission_pct"] / 100, bh,
                      bh if leg.payload_kg == 0 else 0.0, payload, cap)

    def fly_leg(self, af: Airframe, leg: Leg, revenue: float, charter_done: bool = False,
                actual: Optional[dict] = None) -> Result:
        """Settle one leg: costs today, revenue owed by customers in receivable_days."""
        res = self.leg_result(af, leg, revenue, actual)
        revenue = res.revenue
        self._book("hire", -res.hire, f"{af.name} {leg.o}-{leg.d} {res.block_hours:.1f} BH")
        self._book("fuel", -res.fuel)
        self._book("fees", -res.fees)
        if res.insurance:
            self._book("insurance", -res.insurance)
        if revenue:
            self.receivables.append((self.day + self.p["company"]["receivable_days"], revenue, res.commission))
        n = sum(map(job_share, leg.jobs))        # a piece counts for its share of the shipment
        self.counts["jobs"] += n
        self.reputation += self.p["reputation"]["per_job_delivered"] * n
        self.counts["legs"] += 1
        self.counts["ferry_legs"] += leg.payload_kg == 0
        if charter_done:
            self.counts["charters_flown"] += 1
            self.reputation += self.p["reputation"]["per_charter_flown"]
        af.location = leg.d
        af.bh_since_check += res.block_hours
        for k in ("revenue", "hire", "fuel", "fees", "insurance", "block_hours", "ferry_hours",
                  "payload_kg", "capacity_kg"):
            self.totals[k] += getattr(res, k)
        return res

    def finish_mission(self, af: Airframe, block_hours: float) -> float:
        """After a mission's last leg (or when it is abandoned): the hire's minimum
        block hours, then a maintenance check if one is due. Returns the top-up."""
        hp = self.p["hire"]["types"][af.code]
        top = hp["usd_per_bh"] * max(0.0, hp["min_bh"] - block_hours) * (1 - self.p["hire"]["captain_discount_pct"] / 100)
        if top > 0:
            self._book("hire", -top, f"{af.name} minimum hire {hp['min_bh']} BH")
            self.totals["hire"] += top
        mp = self.p["maintenance"]
        if af.bh_since_check >= mp["check_every_bh"][af.code]:
            af.bh_since_check = 0
            af.available_day = self.day + 1 + mp["downtime_days"]
        return top

    def end_day(self, res: Optional[Result], m: Optional[Mission]) -> None:
        r = self.p["reputation"]
        self.counts["sessions"] += 1
        if res is None:
            self.reputation += r["per_empty_session"]
        self.reputation = max(r["min"], min(r["max"], self.reputation))
        self.history.append({
            "day": self.day, "date": self.today.isoformat(), "cash": round(self.cash),
            "equity": round(self.equity), "reputation": round(self.reputation, 1),
            "market": round(self.market, 3), "fuel": round(self.fuel_index, 3),
            "profit": round(res.profit) if res else 0,
            "mission": (f"{m.airframe.name} " + " ".join(f"{l.o}-{l.d}" for l in m.legs)
                        + (f" [{m.charter['contract_id']}]" if m.charter else "")) if m else None,
        })
