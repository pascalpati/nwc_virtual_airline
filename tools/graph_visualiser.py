#!/usr/bin/env python3
"""
NWC Graph Visualiser — Pyvis
Pulls Airport, Aircraft, CONNECTS and CargoJob data from Neo4j.
Output: output/network_graph.html
Run:    python tools/graph_visualiser.py
"""

import sys, webbrowser
from collections import defaultdict
from pathlib import Path
from pyvis.network import Network

ROOT     = Path(__file__).resolve().parent.parent
OUT_DIR  = ROOT / "output"
OUT_FILE = OUT_DIR / "network_graph.html"

sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv
load_dotenv(ROOT / ".env")

# ── Colour palettes ───────────────────────────────────────────────────────────
REGION_COLOUR = {
    "Europe":        "#4499FF",
    "North America": "#FF8800",
    "Asia":          "#E74C3C",
    "Oceania":       "#00CC66",
}

TIER_COLOUR = {
    "intercontinental": "#FFD700",
    "regional":         "#4ECDC4",
    "feeder":           "#95E06C",
    "stol":             "#FF6B35",
}

AIRFRAME_COLOUR = {
    "MD11":  "#E74C3C",
    "B77L":  "#9B59B6",
    "B738":  "#3498DB",
    "RJ1H":  "#00CC66",
    "C208":  "#F39C12",
    "K100":  "#FF6B35",
    "A333":  "#E67E22",
    "A306":  "#95A5A6",
}

# ── Load from graph ───────────────────────────────────────────────────────────
def load_from_graph():
    from src.knowledge_graph.graph_client import GraphClient
    gc = GraphClient.get()

    airports = gc.query(
        "MATCH (ap:Airport) "
        "RETURN ap.icao AS icao, ap.name AS name, ap.region AS region, "
        "ap.node_role AS node_role, "
        "ap.cargo_demand_index AS cargo_demand_index "
        "ORDER BY ap.icao"
    )

    connects = gc.query(
        "MATCH (o:Airport)-[c:CONNECTS]->(d:Airport) "
        "RETURN o.icao AS frm, d.icao AS to, "
        "c.tier AS tier, c.distance_nm AS distance_nm"
    )

    aircraft = gc.query(
        "MATCH (ac:Aircraft {status:'active'})-[:STATIONED_AT]->(ap:Airport) "
        "RETURN ac.name AS name, ac.airframe_icao AS airframe_icao, "
        "ap.icao AS station_icao "
        "ORDER BY ap.icao, ac.name"
    )

    jobs = gc.query(
        "MATCH (cj:CargoJob {status:'AVAILABLE'}) "
        "-[:ORIGINATES_AT]->(o:Airport), "
        "(cj)-[:DESTINED_FOR]->(d:Airport) "
        "RETURN o.icao AS o_icao, d.icao AS d_icao"
    )

    gc.close()
    print(
        f"  Graph → {len(airports)} airports | {len(connects)} routes | "
        f"{len(aircraft)} aircraft | {len(jobs)} cargo jobs"
    )
    return airports, connects, aircraft, jobs

# ── Build Pyvis network ───────────────────────────────────────────────────────
def build(airports, connects, aircraft, jobs):
    net = Network(
        height="100vh", width="100%",
        bgcolor="#0f0f1e", font_color="#dddddd",
        directed=True,
        notebook=False,
    )
    net.barnes_hut(gravity=-8000, central_gravity=0.3,
                   spring_length=200, spring_strength=0.04)

    # ── Airport nodes ─────────────────────────────────────────────────────────
    for ap in airports:
        idx    = ap["cargo_demand_index"] or 1
        size   = 10 + int(idx / 100 * 30)        # 10–40 px
        colour = REGION_COLOUR.get(ap["region"], "#AAAAAA")
        label  = ap["icao"]
        title  = (
            f"<b>{ap['icao']}</b> — {ap['name']}<br>"
            f"Region: {ap['region']}<br>"
            f"Role: {ap['node_role']}<br>"
            f"Demand index: {idx}"
        )
        net.add_node(
            ap["icao"], label=label, title=title,
            size=size, color=colour,
            font={"size": 11, "color": "#ffffff"},
            shape="dot",
        )

    # ── Aircraft nodes ────────────────────────────────────────────────────────
    for ac in aircraft:
        node_id = f"ac::{ac['name']}"
        colour  = AIRFRAME_COLOUR.get(ac["airframe_icao"], "#CCCCCC")
        net.add_node(
            node_id, label=ac["airframe_icao"],
            title=f"<b>{ac['name']}</b><br>Type: {ac['airframe_icao']}",
            size=6, color=colour, shape="triangle",
            font={"size": 8, "color": "#cccccc"},
        )
        net.add_edge(
            node_id, ac["station_icao"],
            color="#555555", width=1, dashes=True,
            title=f"{ac['name']} stationed at {ac['station_icao']}",
            arrows="none",
        )

    # ── CONNECTS edges ────────────────────────────────────────────────────────
    for c in connects:
        colour = TIER_COLOUR.get(c["tier"], "#888888")
        dist   = f"{c['distance_nm']:.0f} nm" if c["distance_nm"] else ""
        net.add_edge(
            c["frm"], c["to"],
            color=colour, width=2,
            title=f"{c['frm']} → {c['to']}  |  {c['tier']}  |  {dist}",
            arrows="to",
        )

    # ── Cargo flow edges (aggregated O-D) ─────────────────────────────────────
    od: dict = defaultdict(int)
    for j in jobs:
        od[(j["o_icao"], j["d_icao"])] += 1

    for (frm, to), count in od.items():
        net.add_edge(
            frm, to,
            color="#FFD70066", width=max(1, min(6, count)),
            title=f"📦 {count} cargo jobs  {frm} → {to}",
            dashes=True, arrows="to",
        )

    return net

# ── Save & open ───────────────────────────────────────────────────────────────
OUT_DIR.mkdir(exist_ok=True)
airports, connects, aircraft, jobs = load_from_graph()
net = build(airports, connects, aircraft, jobs)
net.save_graph(str(OUT_FILE))
print(f"Graph saved → {OUT_FILE}")
webbrowser.open(OUT_FILE.as_uri())
