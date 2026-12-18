"""local_map.py — offline map of one simulated cargo cycle and its flight plan.

No Neo4j, Bedrock or AWS needed: reads data/*.json, generates one cargo
cycle with the same generators the Lambda uses, prices every scheduled
route for every allowed aircraft type with the same economics the planning
agent sees, and writes a Leaflet page to visualisation/output/local_map.html
(git-ignored; regenerate it whenever the data or economics change).

    python visualisation/local_map.py                 # today, random cycle
    python visualisation/local_map.py --date 2025-07-15 --seed 42 --open

The page loads Leaflet and the Esri basemap from the internet; the data is
embedded, so no server is needed in a normal browser.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
import webbrowser
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.tools.cargo_job_tool import (  # noqa: E402
    calculate_job_count, generate_single_job, generate_contract_job, _generate_surge_job,
    SURGE_PROB,
)
from src.tools.contracts import contract_leg, contract_flight_revenue  # noqa: E402
from src.tools.flight_calculator import (  # noqa: E402
    calculate_revenue, calculate_total_profit, haversine_nm,
)
from src.tools.payload_range import route_capability  # noqa: E402
from src.tools.routes import load_routes, route_pairs, allowed_types  # noqa: E402

OUT = Path(__file__).resolve().parent / "output" / "local_map.html"


class _FakeGraph:
    """Answers the one query generate_contract_job makes (contract aircraft)."""

    def __init__(self, fleet: list[dict]):
        self.fleet = fleet

    def query(self, cypher: str, params: dict) -> list[dict]:
        if "MATCH (ac:Aircraft)" in cypher:
            return [a for a in self.fleet if a["newsky_code"] in params["codes"]]
        return []


def generate_cycle(airports: dict, pairs: dict, fleet: list[dict], dt: datetime) -> list[dict]:
    """One cargo cycle, mirroring cargo_job_tool.run_cycle without the graph."""
    gc = _FakeGraph(fleet)
    dests_by_origin: dict[str, list[str]] = defaultdict(list)
    for o, d in pairs:
        dests_by_origin[o].append(d)
    jobs = []

    def add(job, o, d, surge=False):
        if job:
            jobs.append({**job, "origin": o, "dest": d, "surge": surge})

    for o, dests in sorted(dests_by_origin.items()):
        origin = airports[o]
        per_kg = []
        for d in dests:
            hit = contract_leg(o, d)
            if hit:
                add(generate_contract_job(gc, origin, airports[d], hit[0], hit[1], dt), o, d)
            else:
                per_kg.append(d)
        if not per_kg:
            continue
        bonus = max(0, calculate_job_count(origin, dt) - 2 * len(per_kg))
        for d in per_kg:
            for _ in range(2):
                add(generate_single_job(origin, airports[d], dt), o, d)
        for _ in range(bonus):
            d = random.choice(per_kg)
            add(generate_single_job(origin, airports[d], dt), o, d)
        if random.random() < SURGE_PROB.get(origin.get("node_role", "focus_city"), 0.0):
            d = random.choice(per_kg)
            add(_generate_surge_job(origin, airports[d], dt), o, d, surge=True)
    return jobs


def live_revenue(job: dict, nm: float, o: dict, d: dict) -> float:
    return calculate_revenue(
        weight_kg=job["weight_kg"], distance_nm=nm, cargo_type=job["cargo_type"],
        demand_index=int(job.get("demand_index") or 50),
        rate_jitter=float(job.get("rate_jitter") or 1.0),
        origin_country=o.get("country_code"), dest_country=d.get("country_code"))


def _toward_home(o: dict, d: dict, home: dict | None) -> bool:
    return bool(home) and home["icao"] != o["icao"] and (
        d["icao"] == home["icao"]
        or haversine_nm(d["lat"], d["lon"], home["lat"], home["lon"])
        < haversine_nm(o["lat"], o["lon"], home["lat"], home["lon"]))


def plan_flights(routes: list[dict], fleet: list[dict], airports: dict) -> list[dict]:
    """Greedy stand-in for the planning agent: each aircraft flies at most one
    leg from where it is, the best-paying one still unclaimed.  Loss-making
    legs are flown only as backhauls (toward the aircraft's own home base and
    losing less than flying that leg empty), as in flight_planning_agent."""
    by_origin: dict[str, list[dict]] = defaultdict(list)
    for r in routes:
        by_origin[r["o"]].append(r)
    taken: set[tuple] = set()
    flights = []
    for ac in sorted(fleet, key=lambda a: -(a.get("max_cargo_weight_kg") or 0)):
        here = ac.get("current_icao") or ac["station_icao"]
        home = airports.get(ac.get("home_base_icao") or ac["station_icao"])
        best = None
        for r in by_origin.get(here, []):
            if (r["o"], r["d"]) in taken:
                continue
            opt = next((x for x in r["options"] if x["type"] == ac["newsky_code"] and "profit" in x), None)
            if not opt:
                continue
            if opt["verdict"] in ("profitable", "contract"):
                kind = opt["verdict"]
            elif (_toward_home(airports[r["o"]], airports[r["d"]], home)
                  and -opt["profit"] < opt.get("empty_cost", 0)):
                kind = "backhaul"
            else:
                continue
            if best is None or opt["profit"] > best[1]["profit"]:
                best = (r, opt, kind)
        if best:
            r, opt, kind = best
            taken.add((r["o"], r["d"]))
            flights.append({"aircraft": ac["name"], "type": ac["newsky_code"], "o": r["o"], "d": r["d"],
                            "kind": kind, "path": r["path"], "nm": r["nm"],
                            **{k: opt.get(k) for k in ("load_kg", "cap_kg", "load_factor", "revenue",
                                                       "cost", "profit", "margin", "jobs")}})
    return flights


def plan_route(o: dict, d: dict, airframes: list[str], jobs: list[dict],
               types: dict[str, dict], dt: datetime) -> dict:
    """Price the route for every allowed type; pick the best option."""
    nm = haversine_nm(o["lat"], o["lon"], d["lat"], d["lon"])
    fuel_price = o.get("fuel_price_usd_per_kg")
    options = []
    for code in allowed_types(airframes):
        ac = types.get(code)
        if not ac:
            continue
        cap = route_capability(ac, nm, o, d, dt)
        opt = {"type": code, "status": cap["status"], "cap_kg": cap.get("max_payload_kg") or 0,
               "airport_limited": cap.get("airport_limited")}
        if cap["status"] in ("out_of_range", "unknown") or opt["cap_kg"] <= 0:
            options.append({**opt, "verdict": "out of range"})
            continue

        contract_jobs = [j for j in jobs if j.get("contract_id")]
        if contract_jobs and cap["status"] == "contract":
            j = contract_jobs[0]
            load = min(j["weight_kg"], opt["cap_kg"])
            revenue = contract_flight_revenue(
                _contract(j), nm, ac["fuel_burn_kg_hr"], ac["airframe_icao"], o, d, load)
            picked = [j["job_id"]]
        else:
            # Fill the aircraft with the best-paying jobs per kg first
            priced = sorted(((live_revenue(j, nm, o, d), j) for j in jobs if not j.get("contract_id")),
                            key=lambda rj: rj[0] / max(rj[1]["weight_kg"], 1), reverse=True)
            load = revenue = 0.0
            picked = []
            for rev, j in priced:
                if load + j["weight_kg"] <= opt["cap_kg"]:
                    load += j["weight_kg"]
                    revenue += rev
                    picked.append(j["job_id"])
        if not picked:
            options.append({**opt, "verdict": "no cargo"})
            continue

        profit, costs = calculate_total_profit(revenue, nm, ac["fuel_burn_kg_hr"], ac["airframe_icao"],
                                               fuel_price, origin_airport=o, dest_airport=d,
                                               payload_kg=load)
        if cap["status"] == "contract":
            verdict = "contract"
        elif profit >= 0:
            verdict = "profitable"
        else:
            verdict = "loss"
            _, empty = calculate_total_profit(0, nm, ac["fuel_burn_kg_hr"], ac["airframe_icao"],
                                              fuel_price, origin_airport=o, dest_airport=d,
                                              payload_kg=0)
            opt["empty_cost"] = round(empty["total"])
        options.append({**opt, "verdict": verdict, "load_kg": round(load), "revenue": round(revenue),
                        "cost": round(costs["total"]), "profit": round(profit),
                        "margin": round(profit / revenue * 100, 1) if revenue else None,
                        "load_factor": round(load / opt["cap_kg"] * 100) if opt["cap_kg"] else 0,
                        "jobs": picked, "costs": {k: round(v) for k, v in costs.items()}})

    rank = {"contract": 0, "profitable": 0, "loss": 2, "no cargo": 3, "out of range": 4}
    priced = [x for x in options if "profit" in x]
    best = (max(priced, key=lambda x: (-rank[x["verdict"]], x["profit"])) if priced
            else (options[0] if options else None))
    return {"nm": round(nm), "options": options, "best": best}


_CONTRACTS: dict[str, dict] = {}


def _contract(job: dict) -> dict:
    from src.tools.contracts import contract_by_id
    return _CONTRACTS.setdefault(job["contract_id"], contract_by_id(job["contract_id"]))


def great_circle(o: dict, d: dict, n: int = 32) -> list[list[float]]:
    la1, lo1, la2, lo2 = map(math.radians, (o["lat"], o["lon"], d["lat"], d["lon"]))
    dd = 2 * math.asin(math.sqrt(math.sin((la2 - la1) / 2) ** 2
                                 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2))
    if dd == 0:
        return [[o["lat"], o["lon"]], [d["lat"], d["lon"]]]
    pts, prev = [], None
    for i in range(n + 1):
        f = i / n
        a, b = math.sin((1 - f) * dd) / math.sin(dd), math.sin(f * dd) / math.sin(dd)
        x = a * math.cos(la1) * math.cos(lo1) + b * math.cos(la2) * math.cos(lo2)
        y = a * math.cos(la1) * math.sin(lo1) + b * math.cos(la2) * math.sin(lo2)
        z = a * math.sin(la1) + b * math.sin(la2)
        lat, lon = math.degrees(math.atan2(z, math.hypot(x, y))), math.degrees(math.atan2(y, x))
        if prev is not None:                  # keep the line continuous across the date line
            while lon - prev > 180:
                lon -= 360
            while lon - prev < -180:
                lon += 360
        prev = lon
        pts.append([round(lat, 3), round(lon, 3)])
    return pts


def build(dt: datetime, seed: int | None) -> dict:
    if seed is not None:
        random.seed(seed)
    airports = {a["icao"]: a for a in
                json.loads((ROOT / "data/airports.json").read_text(encoding="utf-8"))["airports"]}
    fleet_raw = [a for a in json.loads((ROOT / "data/fleet.json").read_text(encoding="utf-8"))["fleet"]
                 if a.get("status") == "active"]
    types: dict[str, dict] = {}
    for a in fleet_raw:
        types.setdefault(a["newsky_code"], a)
    pairs = route_pairs(load_routes())

    jobs = generate_cycle(airports, pairs, fleet_raw, dt)
    jobs_by_pair: dict[tuple, list] = defaultdict(list)
    for j in jobs:
        jobs_by_pair[(j["origin"], j["dest"])].append(j)

    routes = []
    for (o, d), p in sorted(pairs.items()):
        plan = plan_route(airports[o], airports[d], p["airframes"], jobs_by_pair[(o, d)], types, dt)
        routes.append({"o": o, "d": d, "numbers": p["numbers"], "airframes": p["airframes"],
                       "path": great_circle(airports[o], airports[d]), **plan})

    stationed = defaultdict(list)
    for a in fleet_raw:
        stationed[a["station_icao"]].append(f"{a['name']} ({a['newsky_code']})")

    out_jobs = [{k: j.get(k) for k in ("job_id", "origin", "dest", "cargo_type", "weight_kg",
                                       "revenue_usd", "contract_id", "description", "surge",
                                       "expires_at")} for j in jobs]
    for j, src in zip(out_jobs, jobs):
        o, d = airports[src["origin"]], airports[src["dest"]]
        if not src.get("contract_id"):
            j["revenue_usd"] = round(live_revenue(src, haversine_nm(o["lat"], o["lon"], d["lat"], d["lon"]), o, d))
        j["revenue_usd"] = round(j["revenue_usd"] or 0)
        j["weight_kg"] = round(j["weight_kg"])

    flights = plan_flights(routes, fleet_raw, airports)
    used = {r["o"] for r in routes} | {r["d"] for r in routes}
    aps = [{"icao": i, "name": a.get("name"), "lat": a["lat"], "lon": a["lon"],
            "region": a.get("region"), "demand": a.get("cargo_demand_index"),
            "elev": a.get("elevation_ft"), "runway": a.get("longest_runway_ft"),
            "types": a.get("typical_cargo_types"), "aircraft": stationed.get(i, [])}
           for i, a in sorted(airports.items()) if i in used]
    return {"generated": dt.isoformat(timespec="minutes"), "seed": seed,
            "airports": aps, "routes": routes, "jobs": out_jobs, "flights": flights}


HTML = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>NWC — local cargo cycle map</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.css"/>
<style>
 :root{--bg:#0f1418;--panel:#161d23;--line:#26313a;--text:#d8e0e6;--muted:#8a99a6;
  --good:#2fb36b;--ok:#9acd32;--thin:#e0b43a;--back:#4ea3e0;--bad:#e0544a;--con:#b07ce8;--none:#5b6670}
 *{box-sizing:border-box} body{margin:0;font:13px/1.4 system-ui,Segoe UI,sans-serif;background:var(--bg);color:var(--text);display:grid;grid-template-columns:1fr 440px;height:100vh}
 #map{height:100vh} aside{background:var(--panel);border-left:1px solid var(--line);display:flex;flex-direction:column;min-height:0}
 header{padding:12px 14px;border-bottom:1px solid var(--line)} h1{font-size:15px;margin:0 0 4px} .muted{color:var(--muted)}
 .kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin-top:10px}
 .kpi{background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:6px 8px} .kpi b{display:block;font-size:15px}
 .filters{display:flex;flex-wrap:wrap;gap:6px;padding:8px 14px;border-bottom:1px solid var(--line)}
 .chip{border:1px solid var(--line);border-radius:12px;padding:2px 9px;cursor:pointer;user-select:none;display:flex;align-items:center;gap:5px}
 .chip.off{opacity:.35} .dot{width:9px;height:9px;border-radius:50%;display:inline-block}
 .tablewrap{overflow:auto;flex:1} table{width:100%;border-collapse:collapse} th,td{padding:5px 8px;border-bottom:1px solid var(--line);text-align:left;white-space:nowrap}
 th{position:sticky;top:0;background:var(--panel);cursor:pointer;color:var(--muted);font-weight:600} tr:hover td{background:#1d262e;cursor:pointer}
 td.num,th.num{text-align:right} .leaflet-popup-content-wrapper,.leaflet-popup-tip{background:var(--panel);color:var(--text)}
 .leaflet-popup-content{margin:10px 12px;font-size:12px;max-height:340px;overflow:auto} .pop table td{padding:2px 6px;border:0}
 .tag{border-radius:4px;padding:0 5px;font-size:11px;color:#0b0f12;font-weight:600}
 input[type=search]{background:var(--bg);border:1px solid var(--line);color:var(--text);border-radius:6px;padding:3px 8px;flex:1;min-width:120px}
</style></head><body>
<div id="map"></div>
<aside>
 <header><h1>NWC — simulated cargo cycle</h1>
  <div class="muted" id="sub"></div>
  <div class="kpis" id="kpis"></div></header>
 <div class="filters" id="filters"></div>
 <div class="tablewrap"><table id="tbl"><thead><tr>
  <th data-k="route">Route</th><th data-k="type">Type</th><th data-k="verdict">Verdict</th>
  <th class="num" data-k="load">Load t</th><th class="num" data-k="profit">Profit $</th><th class="num" data-k="margin">Margin</th>
 </tr></thead><tbody></tbody></table></div>
</aside>
<script src="https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
const DATA = __DATA__;
const COL = {profitable:null, contract:'var(--con)', backhaul:'var(--back)', loss:'var(--bad)', 'no cargo':'var(--none)', 'out of range':'var(--none)'};
const css = v => getComputedStyle(document.documentElement).getPropertyValue(v.slice(4,-1)).trim();
function colour(b){ if(!b) return css('var(--none)');
  if(b.verdict==='profitable') return css(b.margin>=30?'var(--good)':b.margin>=15?'var(--ok)':'var(--thin)');
  return css(COL[b.verdict]); }
const fmt = n => n==null?'–':Math.round(n).toLocaleString('en-US');
const jobsById = Object.fromEntries(DATA.jobs.map(j=>[j.job_id,j]));
const jobsByPair = {}; DATA.jobs.forEach(j=>{(jobsByPair[j.origin+'-'+j.dest] ||= []).push(j)});

const map = L.map('map',{worldCopyJump:true,zoomSnap:.5}).setView([35,10],2.5);
L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}',
  {attribution:'Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ',maxZoom:16}).addTo(map);

const verdicts=['profitable','contract','loss','no cargo','out of range'];
const shown=new Set(verdicts); let query='';
const layers=[];
DATA.routes.forEach(r=>{
  const b=r.best, c=colour(b);
  const w = b && b.load_kg ? 1.5+Math.min(5,b.load_kg/20000) : 1;
  const line=L.polyline(r.path,{color:c,weight:w,opacity:.55,dashArray:b&&b.verdict==='contract'?'6 5':null});
  line.bindPopup(()=>routePopup(r),{maxWidth:420}); line.on('mouseover',()=>line.setStyle({weight:w+3})).on('mouseout',()=>line.setStyle({weight:w}));
  layers.push({r,line});
});
function routePopup(r){
  const jobs=jobsByPair[r.o+'-'+r.d]||[];
  let h=`<div class="pop"><b>${r.o} → ${r.d}</b> &nbsp;${r.nm} nm &nbsp;<span class="muted">NWC ${r.numbers.join(', ')} · ${r.airframes.join('/')||'any'}</span><table>`;
  h+='<tr class="muted"><td>Type</td><td>Verdict</td><td>Cap t</td><td>Load t</td><td>Revenue</td><td>Cost</td><td>Profit</td><td>Margin</td></tr>';
  r.options.forEach(o=>{h+=`<tr><td>${o.type}</td><td><span class="tag" style="background:${colour(o)}">${o.verdict}</span></td><td>${(o.cap_kg/1000).toFixed(1)}</td>
   <td>${o.load_kg?(o.load_kg/1000).toFixed(1):'–'}</td><td>${fmt(o.revenue)}</td><td>${fmt(o.cost)}</td><td>${fmt(o.profit)}</td><td>${o.margin??'–'}${o.margin!=null?'%':''}</td></tr>`;
   if(o.empty_cost) h+=`<tr><td></td><td colspan=7 class="muted">flying it empty would cost $${fmt(o.empty_cost)} — acceptable as a backhaul toward an aircraft's home base</td></tr>`;
   if(o.airport_limited) h+=`<tr><td></td><td colspan=7 class="muted">payload cut by ${o.airport_limited} limit</td></tr>`;});
  h+='</table>';
  if(r.best && r.best.costs){const c=r.best.costs; h+=`<div class="muted" style="margin-top:6px">Costs (${r.best.type}): fuel ${fmt(c.fuel)} · crew ${fmt(c.crew)} · mx ${fmt(c.maintenance)} · lease ${fmt(c.positioning_accommodation)} · landing ${fmt(c.landing_fee)} · handling ${fmt(c.handling_fee)} · ATC ${fmt(c.atc_overflight)} · ins ${fmt(c.insurance)}</div>`;}
  h+=`<div style="margin-top:8px"><b>${jobs.length} job(s)</b></div><table>`;
  const picked=new Set(r.best&&r.best.jobs||[]);
  jobs.sort((a,b)=>b.revenue_usd-a.revenue_usd).forEach(j=>{h+=`<tr><td>${picked.has(j.job_id)?'✓':''}</td><td>${j.cargo_type}${j.surge?' ⚡':''}</td><td>${fmt(j.weight_kg)} kg</td><td>$${fmt(j.revenue_usd)}</td><td class="muted">${j.contract_id?j.contract_id+' — '+(j.description||''):''}</td></tr>`});
  return h+'</table><div class="muted">✓ = loaded on the recommended flight · ⚡ surge</div></div>';
}
DATA.airports.forEach(a=>{
  const out=DATA.jobs.filter(j=>j.origin===a.icao), t=out.reduce((s,j)=>s+j.weight_kg,0)/1000;
  const m=L.circleMarker([a.lat,a.lon],{radius:3+Math.sqrt(t)*0.9,color:a.aircraft.length?'#fff':'#8a99a6',weight:a.aircraft.length?2:1,fillColor:'#4ea3e0',fillOpacity:.55}).addTo(map);
  const byType={}; out.forEach(j=>byType[j.cargo_type]=(byType[j.cargo_type]||0)+j.weight_kg);
  m.bindTooltip(`${a.icao} · ${t.toFixed(0)} t waiting`);
  m.bindPopup(`<div class="pop"><b>${a.icao}</b> ${a.name||''}<br><span class="muted">${a.region} · demand ${a.demand} · elev ${fmt(a.elev)} ft · runway ${fmt(a.runway)} ft</span>
   <div style="margin-top:6px"><b>${out.length} jobs, ${t.toFixed(1)} t</b> outbound</div><table>${Object.entries(byType).sort((x,y)=>y[1]-x[1]).map(([k,v])=>`<tr><td>${k}</td><td>${(v/1000).toFixed(1)} t</td></tr>`).join('')}</table>
   <div style="margin-top:6px"><b>Aircraft based</b><br>${a.aircraft.join('<br>')||'<span class="muted">none</span>'}</div></div>`);
});

// Planned flights: one per aircraft (greedy stand-in for the planning agent)
const planned=L.layerGroup().addTo(map);
DATA.flights.forEach(f=>{
  const c=colour({verdict:f.kind==='profitable'?'profitable':f.kind,margin:f.margin});
  L.polyline(f.path,{color:'#fff',weight:7,opacity:.25}).addTo(planned);
  const l=L.polyline(f.path,{color:c,weight:4,opacity:1}).addTo(planned);
  l.bindPopup(`<div class="pop"><b>${f.aircraft}</b> (${f.type})<br>${f.o} → ${f.d} · ${f.nm} nm · <span class="tag" style="background:${c}">${f.kind}</span><table>
   <tr><td>Load</td><td>${fmt(f.load_kg)} kg of ${fmt(f.cap_kg)} (${f.load_factor}%)</td></tr><tr><td>Revenue</td><td>$${fmt(f.revenue)}</td></tr>
   <tr><td>Cost</td><td>$${fmt(f.cost)}</td></tr><tr><td>Profit</td><td>$${fmt(f.profit)} (${f.margin}%)</td></tr><tr><td>Jobs</td><td>${f.jobs.length}</td></tr></table></div>`);
});
function render(){
  layers.forEach(({r,line})=>{const v=r.best?r.best.verdict:'out of range';
    const on=shown.has(v)&&(!query||(r.o+r.d+r.numbers.join(' ')).toLowerCase().includes(query));
    on?line.addTo(map):line.remove();});
  const rows=layers.filter(({r,line})=>map.hasLayer(line)).map(({r,line})=>({r,line,route:r.o+'→'+r.d,type:r.best?.type||'',verdict:r.best?.verdict||'',
     load:r.best?.load_kg||0,profit:r.best?.profit??-1e12,margin:r.best?.margin??-1e9}));
  rows.sort((a,b)=>sortDir*((a[sortK]>b[sortK])-(a[sortK]<b[sortK])));
  const tb=document.querySelector('#tbl tbody'); tb.innerHTML='';
  rows.forEach(x=>{const tr=document.createElement('tr'), b=x.r.best||{};
    tr.innerHTML=`<td>${x.route}</td><td>${x.type}</td><td><span class="tag" style="background:${colour(b)}">${x.verdict}</span></td>
     <td class="num">${b.load_kg?(b.load_kg/1000).toFixed(1):'–'}</td><td class="num">${fmt(b.profit)}</td><td class="num">${b.margin!=null?b.margin+'%':'–'}</td>`;
    tr.onclick=()=>{map.fitBounds(x.line.getBounds(),{padding:[60,60],maxZoom:6}); x.line.openPopup();}; tb.appendChild(tr);});
}
let sortK='profit', sortDir=-1;
document.querySelectorAll('th').forEach(th=>th.onclick=()=>{const k=th.dataset.k; sortDir=k===sortK?-sortDir:-1; sortK=k; render();});

const fl=document.getElementById('filters');
verdicts.forEach(v=>{const c=document.createElement('span'); c.className='chip';
  c.innerHTML=`<span class="dot" style="background:${colour({verdict:v,margin:40})}"></span>${v} (${layers.filter(l=>(l.r.best?.verdict||'out of range')===v).length})`;
  c.onclick=()=>{shown.has(v)?shown.delete(v):shown.add(v); c.classList.toggle('off'); render();}; fl.appendChild(c);});
const pc=document.createElement('span'); pc.className='chip';
pc.innerHTML=`<span class="dot" style="background:#fff"></span>planned flights (${DATA.flights.length})`;
pc.onclick=()=>{map.hasLayer(planned)?planned.remove():planned.addTo(map); pc.classList.toggle('off');}; fl.appendChild(pc);
const s=document.createElement('input'); s.type='search'; s.placeholder='Filter ICAO / flight no.'; s.oninput=()=>{query=s.value.toLowerCase(); render();}; fl.appendChild(s);

const flown=DATA.flights;
const P=flown.reduce((s,b)=>s+b.profit,0), R=flown.reduce((s,b)=>s+b.revenue,0);
document.getElementById('sub').textContent=`Cycle ${DATA.generated}${DATA.seed!=null?' · seed '+DATA.seed:''} · ${DATA.jobs.length} jobs · ${DATA.routes.length} scheduled routes. Thin lines = every route at its best aircraft type (green ≥30% margin, lime ≥15%, amber <15%; width = load). Bold lines = planned flights, one per aircraft from where it is based.`;
document.getElementById('kpis').innerHTML=[
 ['Jobs',DATA.jobs.length],['Tonnes',fmt(DATA.jobs.reduce((s,j)=>s+j.weight_kg,0)/1000)],
 ['Planned flights',flown.length],['Plan margin',R?(P/R*100).toFixed(1)+'%':'–'],
 ['Plan revenue $',fmt(R)],['Plan profit $',fmt(P)],['Routes in profit',layers.filter(l=>['profitable','contract'].includes(l.r.best?.verdict)).length],['Routes at a loss',layers.filter(l=>l.r.best?.verdict==='loss').length]
].map(([k,v])=>`<div class="kpi"><span class="muted">${k}</span><b>${v}</b></div>`).join('');
render();
</script></body></html>
"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", help="cycle date YYYY-MM-DD (default: now)")
    ap.add_argument("--seed", type=int, help="random seed for a repeatable cycle")
    ap.add_argument("--open", action="store_true", help="open the page in the default browser")
    args = ap.parse_args()
    dt = (datetime.fromisoformat(args.date).replace(hour=12, tzinfo=timezone.utc)
          if args.date else datetime.now(timezone.utc))
    data = build(dt, args.seed)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(HTML.replace("__DATA__", json.dumps(data, separators=(",", ":"))), encoding="utf-8")
    v = defaultdict(int)
    for r in data["routes"]:
        v[(r["best"] or {}).get("verdict", "out of range")] += 1
    print(f"{len(data['jobs'])} jobs, {len(data['routes'])} routes: {dict(v)}")
    f = data["flights"]
    rev, prof = sum(x["revenue"] for x in f), sum(x["profit"] for x in f)
    print(f"{len(f)} planned flights: "
          f"revenue ${rev:,.0f}, profit ${prof:,.0f} ({prof / rev * 100 if rev else 0:.1f}%)")
    print(f"Wrote {OUT}")
    if args.open:
        webbrowser.open(OUT.as_uri())


if __name__ == "__main__":
    main()
