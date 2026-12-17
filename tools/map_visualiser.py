#!/usr/bin/env python3
"""
NWC Network Map Visualiser
Reads data/airports.json + data/fleet.json + live Neo4j graph → output/network_map.html
Run: python tools/map_visualiser.py
"""

import sys, webbrowser
from collections import defaultdict
from pathlib import Path
import folium

ROOT     = Path(__file__).resolve().parent.parent
OUT_DIR  = ROOT / "output"
OUT_FILE = OUT_DIR / "network_map.html"

sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv
load_dotenv(ROOT / ".env")

# ── Load all data from Neo4j graph ────────────────────────────────────────────
def load_from_graph() -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    """Single connection — loads airports, routes, active fleet, and cargo jobs."""
    from src.knowledge_graph.graph_client import GraphClient
    gc = GraphClient.get()

    airports = gc.query(
        "MATCH (ap:Airport) "
        "RETURN ap.icao AS icao, ap.name AS name, ap.city AS city, "
        "ap.country AS country, ap.lat AS lat, ap.lon AS lon, "
        "ap.node_role AS node_role, "
        "ap.cargo_demand_index AS cargo_demand_index, "
        "ap.annual_cargo_tonnes AS annual_cargo_tonnes, "
        "ap.cargo_terminal AS cargo_terminal, "
        "ap.customs_h24 AS customs_h24, "
        "ap.cold_chain AS cold_chain, "
        "ap.dangerous_goods AS dangerous_goods "
        "ORDER BY ap.icao"
    )

    routes = gc.query(
        "MATCH (o:Airport)-[c:CONNECTS]->(d:Airport) "
        "RETURN o.icao AS frm, d.icao AS to, "
        "c.tier AS tier, c.distance_nm AS distance_nm"
    )

    fleet = gc.query(
        "MATCH (ac:Aircraft {status:'active'})-[:STATIONED_AT]->(ap:Airport) "
        "RETURN ac.name AS name, ac.status AS status, "
        "ac.airframe_icao AS airframe_icao, "
        "ac.airframe_name AS airframe_name, "
        "ap.icao AS station_icao "
        "ORDER BY ap.icao, ac.name"
    )

    jobs = gc.query(
        "MATCH (cj:CargoJob {status:'AVAILABLE'}) "
        "-[:ORIGINATES_AT]->(o:Airport), "
        "(cj)-[:DESTINED_FOR]->(d:Airport) "
        "RETURN o.icao AS o_icao, d.icao AS d_icao, "
        "cj.cargo_type AS cargo_type, "
        "cj.weight_kg AS weight_kg, "
        "cj.revenue_usd AS revenue_usd, "
        "cj.expires_at AS expires_at"
    )

    gc.close()
    print(
        f"  Graph → {len(airports)} airports  |  {len(routes)} routes  |  "
        f"{len(fleet)} aircraft  |  {len(jobs)} cargo jobs"
    )
    return airports, routes, fleet, jobs

airports, routes, fleet, jobs = load_from_graph()

ap_index = {a["icao"]: a for a in airports}

aircraft_at: dict[str, list] = {}
for ac in fleet:
    aircraft_at.setdefault(ac["station_icao"], []).append(ac)

# Aggregate by O-D pair
od_agg: dict = defaultdict(lambda: {"count": 0, "weight": 0, "revenue": 0, "types": defaultdict(int)})
ap_agg: dict = defaultdict(lambda: {"count": 0, "revenue": 0, "types": defaultdict(int)})

for j in jobs:
    key = (j["o_icao"], j["d_icao"])
    od_agg[key]["count"]  += 1
    od_agg[key]["weight"] += j["weight_kg"] or 0
    od_agg[key]["revenue"] += j["revenue_usd"] or 0
    od_agg[key]["types"][j["cargo_type"]] += 1
    for icao in (j["o_icao"], j["d_icao"]):
        ap_agg[icao]["count"]   += 1
        ap_agg[icao]["revenue"] += j["revenue_usd"] or 0
        ap_agg[icao]["types"][j["cargo_type"]] += 1

# ── Styling ───────────────────────────────────────────────────────────────────
ROLE_COLOUR = {
    "hub":          "#FFD700",
    "nz_hub":       "#00CC66",
    "focus_city":   "#4499FF",
    "transit":      "#FF8800",
    "postal_route": "#AAAAAA",
}

CARGO_COLOUR = {
    "express_courier":  "#FF6B35",
    "mail_postal":      "#4ECDC4",
    "general_freight":  "#95A5A6",
    "ecommerce":        "#9B59B6",
    "perishables":      "#2ECC71",
    "pharmaceuticals":  "#E74C3C",
    "automotive_parts": "#3498DB",
    "outsize_heavy":    "#F39C12",
    "dangerous_goods":  "#FF0000",
}

def circle_radius(idx: int) -> int:
    return 5 + int((idx or 1) / 100 * 20)

def popup_html(ap: dict) -> str:
    acs  = aircraft_at.get(ap["icao"], [])
    agg  = ap_agg.get(ap["icao"], {})
    ac_rows = "".join(
        f"<tr><td style='padding:1px 6px 1px 0'><b>{a['airframe_icao']}</b></td>"
        f"<td style='padding:1px 0'>{a['name']}</td></tr>"
        for a in acs
    )
    ac_block = f"<table style='font-size:11px'>{ac_rows}</table>" if acs else "<i>None stationed</i>"
    tonnes   = f"{ap['annual_cargo_tonnes']:,}" if ap.get("annual_cargo_tonnes") else "—"

    # Cargo jobs block
    job_count = agg.get("count", 0)
    job_rev   = agg.get("revenue", 0)
    type_dist = agg.get("types", {})
    if job_count:
        top_types = sorted(type_dist.items(), key=lambda x: -x[1])[:3]
        type_rows = "".join(
            f"<span style='background:{CARGO_COLOUR.get(t,'#888')};"
            f"color:#fff;padding:1px 5px;border-radius:3px;"
            f"font-size:10px;margin:1px;display:inline-block'>"
            f"{t.replace('_',' ')} ×{n}</span>"
            for t, n in top_types
        )
        job_block = (
            f"<b>Open jobs:</b> {job_count} &nbsp;"
            f"<b>Revenue:</b> ${job_rev:,.0f}<br>"
            f"<div style='margin-top:3px'>{type_rows}</div>"
        )
    else:
        job_block = "<i style='color:#999'>No open jobs</i>"

    return (
        f"<div style='font-family:Arial;min-width:230px;max-width:300px'>"
        f"<h3 style='margin:0 0 2px;color:#111'>{ap['icao']}</h3>"
        f"<b style='font-size:12px'>{ap['name']}</b><br>"
        f"<small style='color:#555'>{ap['city']}, {ap['country']}</small>"
        f"<hr style='margin:6px 0'>"
        f"<b>Role:</b> {ap['node_role']}<br>"
        f"<b>Demand index:</b> {ap['cargo_demand_index']}<br>"
        f"<b>Annual cargo:</b> {tonnes} t<br>"
        f"<b>Cargo terminal:</b> {'✅' if ap.get('cargo_terminal') else '❌'} &nbsp;"
        f"<b>Customs 24h:</b> {'✅' if ap.get('customs_h24') else '❌'}<br>"
        f"<b>Cold chain:</b> {'✅' if ap.get('cold_chain') else '❌'} &nbsp;"
        f"<b>DG:</b> {'✅' if ap.get('dangerous_goods') else '❌'}"
        f"<hr style='margin:6px 0'>"
        f"<b>📦 Cargo Jobs:</b><br>{job_block}"
        f"<hr style='margin:6px 0'>"
        f"<b>Aircraft stationed ({len(acs)}):</b><br>{ac_block}"
        f"</div>"
    )

# ── Build map ─────────────────────────────────────────────────────────────────
m = folium.Map(location=[30, 5], zoom_start=3, tiles="CartoDB dark_matter")

fg_airports = folium.FeatureGroup(name="Airports", show=True)
for ap in airports:
    colour = ROLE_COLOUR.get(ap["node_role"], "#FFFFFF")
    folium.CircleMarker(
        location=[ap["lat"], ap["lon"]],
        radius=circle_radius(ap["cargo_demand_index"] or 1),
        color=colour, fill=True, fill_color=colour, fill_opacity=0.85,
        popup=folium.Popup(popup_html(ap), max_width=290),
        tooltip=f"{ap['icao']} · {ap['name']} · idx {ap['cargo_demand_index']}",
    ).add_to(fg_airports)
fg_airports.add_to(m)

# ── Stationed aircraft symbols ────────────────────────────────────────────────
fg_aircraft = folium.FeatureGroup(name="✈ Stationed Aircraft", show=True)
for icao, acs in aircraft_at.items():
    if icao not in ap_index:
        continue
    ap    = ap_index[icao]
    count = len(acs)
    types = ", ".join(sorted({a["airframe_icao"] for a in acs}))
    icon_html = (
        f"<div style='"
        f"font-size:13px;text-align:center;line-height:1;color:#fff;"
        f"text-shadow:0 0 3px #000,0 0 3px #000;pointer-events:none'>"
        f"✈"
        f"<div style='font-size:8px;font-weight:bold;color:#FFD700;"
        f"text-shadow:0 0 2px #000'>{count}</div>"
        f"</div>"
    )
    folium.Marker(
        location=[ap["lat"], ap["lon"]],
        icon=folium.DivIcon(html=icon_html, icon_size=(20, 24), icon_anchor=(10, 12)),
        tooltip=f"✈ {count} aircraft at {icao} — {types}",
    ).add_to(fg_aircraft)
fg_aircraft.add_to(m)

# ── Cargo flow arcs ───────────────────────────────────────────────────────────
fg_flows = folium.FeatureGroup(name="📦 Cargo Flows", show=True)
for (o_icao, d_icao), data in od_agg.items():
    if o_icao not in ap_index or d_icao not in ap_index:
        continue
    o_ap = ap_index[o_icao]
    d_ap = ap_index[d_icao]
    dominant_type = max(data["types"], key=data["types"].get)
    colour  = CARGO_COLOUR.get(dominant_type, "#FFFFFF")
    weight  = max(1, min(8, data["count"] * 1.5))   # 1–8 px
    tooltip = (
        f"{o_icao} → {d_icao}  |  {data['count']} jobs  |  "
        f"{data['weight']:,.0f} kg  |  ${data['revenue']:,.0f}  |  "
        f"dominant: {dominant_type.replace('_',' ')}"
    )
    folium.PolyLine(
        locations=[[o_ap["lat"], o_ap["lon"]], [d_ap["lat"], d_ap["lon"]]],
        color=colour, weight=weight, opacity=0.65, tooltip=tooltip,
    ).add_to(fg_flows)
fg_flows.add_to(m)

# ── Job count badges ───────────────────────────────────────────────────────────
fg_badges = folium.FeatureGroup(name="📊 Job Count", show=True)
for icao, data in ap_agg.items():
    if icao not in ap_index or data["count"] == 0:
        continue
    ap = ap_index[icao]
    badge_html = (
        f"<div style='background:#1a1a2e;color:#FFD700;border:1px solid #FFD700;"
        f"border-radius:50%;width:18px;height:18px;font-size:9px;font-weight:bold;"
        f"text-align:center;line-height:18px;pointer-events:none'>"
        f"{data['count']}</div>"
    )
    folium.Marker(
        location=[ap["lat"] + 0.4, ap["lon"] + 0.4],
        icon=folium.DivIcon(html=badge_html, icon_size=(18, 18), icon_anchor=(9, 9)),
        tooltip=f"📦 {data['count']} open jobs at {icao} · ${data['revenue']:,.0f}",
    ).add_to(fg_badges)
fg_badges.add_to(m)

# ── NWC operated routes (faded, from graph) ───────────────────────────────────
def latlon(icao: str) -> list:
    a = ap_index[icao]
    return [a["lat"], a["lon"]]

fg_routes = folium.FeatureGroup(name="✈ NWC Routes (no freight)", show=True)
for r in routes:
    if r["frm"] not in ap_index or r["to"] not in ap_index:
        continue
    dist = f"{r['distance_nm']:.0f} nm" if r["distance_nm"] else ""
    folium.PolyLine(
        locations=[latlon(r["frm"]), latlon(r["to"])],
        color="#888888", weight=1, opacity=0.35,
        tooltip=f"NWC route: {r['frm']} → {r['to']}  |  {r['tier']}  |  {dist}",
        dash_array="6 4",
    ).add_to(fg_routes)
fg_routes.add_to(m)

# ── Legend ────────────────────────────────────────────────────────────────────
legend = f"""
<div style='position:fixed;bottom:36px;left:36px;z-index:1000;
     background:rgba(15,15,30,0.92);padding:14px 18px;border-radius:10px;
     border:1px solid #444;color:#ddd;font-family:Arial;font-size:12px;
     line-height:1.8;max-height:92vh;overflow-y:auto'>
  <b style='font-size:14px;color:#fff'>✈ NWC Network</b>
  <hr style='border-color:#444;margin:6px 0'>
  <b style='color:#ccc'>Airport Role</b><br>
  <span style='color:#FFD700;font-size:16px'>●</span> Primary Hub (EGNX)<br>
  <span style='color:#00CC66;font-size:16px'>●</span> NZ Hub<br>
  <span style='color:#4499FF;font-size:16px'>●</span> Focus City<br>
  <span style='color:#FF8800;font-size:16px'>●</span> Transit<br>
  <span style='color:#AAAAAA;font-size:16px'>●</span> Postal Route<br>
  <span style='font-size:10px;color:#999'>Circle size = demand index</span>
  <hr style='border-color:#444;margin:6px 0'>
  <b style='color:#ccc'>Stationed Aircraft</b><br>
  <span style='color:#fff;font-size:13px'>✈</span>
  <span style='color:#FFD700;font-size:9px;font-weight:bold'> n</span>
  &nbsp;= aircraft on station<br>
  <span style='font-size:10px;color:#999'>Toggle via layer control ↗</span>
  <hr style='border-color:#444;margin:6px 0'>
  <b style='color:#ccc'>NWC Routes</b><br>
  <span style='color:#888;opacity:0.6'>╌╌</span> Operated route (no freight)
  <hr style='border-color:#444;margin:6px 0'>
  <b style='color:#ccc'>📦 Cargo Flows ({len(jobs)} jobs)</b><br>
  <span style='color:#FF6B35'>━━</span> Express courier<br>
  <span style='color:#4ECDC4'>━━</span> Mail / postal<br>
  <span style='color:#95A5A6'>━━</span> General freight<br>
  <span style='color:#9B59B6'>━━</span> Ecommerce<br>
  <span style='color:#2ECC71'>━━</span> Perishables<br>
  <span style='color:#E74C3C'>━━</span> Pharmaceuticals<br>
  <span style='color:#3498DB'>━━</span> Automotive parts<br>
  <span style='color:#F39C12'>━━</span> Outsize / heavy<br>
  <span style='color:#FF0000'>━━</span> Dangerous goods<br>
  <span style='font-size:10px;color:#999'>Line weight = job count</span><br>
  <span style='font-size:10px;color:#999'>
    <span style='background:#FFD700;color:#1a1a2e;padding:0 3px;
    border-radius:50%'>n</span> = open jobs at airport
  </span>
</div>"""
m.get_root().html.add_child(folium.Element(legend))
folium.LayerControl(collapsed=False).add_to(m)

# ── Save & open ───────────────────────────────────────────────────────────────
OUT_DIR.mkdir(exist_ok=True)
m.save(str(OUT_FILE))
print(f"Map saved → {OUT_FILE}")
webbrowser.open(OUT_FILE.as_uri())
