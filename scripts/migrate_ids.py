"""
migrate_ids.py — Assign airport_id, fleet_id, engine_variant, simbrief_profile_id
to Airport and Aircraft nodes in Neo4j and update the source JSON files.

Safe to re-run (idempotent).
"""
import json, sys
from pathlib import Path
sys.path.insert(0, ".")
from dotenv import load_dotenv; load_dotenv()
from src.knowledge_graph.graph_client import GraphClient

DATA = Path("data")

# ── Airport ID mapping (alphabetical by ICAO) ─────────────────────────────────
AIRPORT_IDS = {
    "CYYZ": 1,  "EDDH": 2,  "EDDK": 3,  "EDDP": 4,  "EGAA": 5,
    "EGNX": 6,  "EGPF": 7,  "EGPH": 8,  "EIDW": 9,  "EINN": 10,
    "EKCH": 11, "ENGM": 12, "EPWA": 13, "ESSA": 14, "KBOS": 15,
    "KDFW": 16, "KJFK": 17, "KLAS": 18, "KLAX": 19, "KMSP": 20,
    "KSFO": 21, "LFBO": 22, "LGAV": 23, "LICJ": 24, "LIRF": 25,
    "LOWW": 26, "LPPT": 27, "LTBJ": 28, "LTFJ": 29, "NZAA": 30,
    "NZCH": 31, "NZGS": 32, "NZMF": 33, "NZMJ": 34, "NZQN": 35,
    "NZRO": 36, "NZTL": 37, "NZWN": 38, "NZWR": 39, "NZWS": 40,
    "RJTT": 41, "VHHH": 42, "VTBS": 43, "YSSY": 44, "ZSPD": 45,
}

# ── Aircraft fleet data keyed by name ─────────────────────────────────────────
FLEET_IDS = {
    # MD-11 GE  (profile 81536_1702556701413)
    "MD-11 GE EU1":              {"fleet_id": "M11", "engine_variant": "GE", "simbrief_profile_id": "81536_1702556701413"},
    "MD-11 GE EU2":              {"fleet_id": "M12", "engine_variant": "GE", "simbrief_profile_id": "81536_1702556701413"},
    "MD-11 GE EU3":              {"fleet_id": "M13", "engine_variant": "GE", "simbrief_profile_id": "81536_1702556701413"},
    # MD-11 PW  (profile 81536_1716573676531)
    "MD-11 PW EU1":              {"fleet_id": "M21", "engine_variant": "PW", "simbrief_profile_id": "81536_1716573676531"},
    "MD-11 PW EU2":              {"fleet_id": "M22", "engine_variant": "PW", "simbrief_profile_id": "81536_1716573676531"},
    "MD-11 PW EU3":              {"fleet_id": "M23", "engine_variant": "PW", "simbrief_profile_id": "81536_1716573676531"},
    "MD-11 PW Shanghai Cargo":   {"fleet_id": "M24", "engine_variant": "PW", "simbrief_profile_id": "81536_1716573676531"},
    "MD-11 Oceania":             {"fleet_id": "M25", "engine_variant": "PW", "simbrief_profile_id": "81536_1716573676531"},
    "MD-11 US 1":                {"fleet_id": "M26", "engine_variant": "PW", "simbrief_profile_id": "81536_1716573676531"},
    "MD-11 US 2":                {"fleet_id": "M27", "engine_variant": "PW", "simbrief_profile_id": "81536_1716573676531"},
    # B777F  (profile 746599_1746819859336)
    "B77F EU 2":                 {"fleet_id": "B01", "simbrief_profile_id": "746599_1746819859336"},
    "B77F EU 4":                 {"fleet_id": "B02", "simbrief_profile_id": "746599_1746819859336"},
    "B77F EU 5":                 {"fleet_id": "B03", "simbrief_profile_id": "746599_1746819859336"},
    "B77F EU 6":                 {"fleet_id": "B04", "simbrief_profile_id": "746599_1746819859336"},
    "B77F US 1":                 {"fleet_id": "B05", "simbrief_profile_id": "746599_1746819859336"},
    "B77F US 2":                 {"fleet_id": "B06", "simbrief_profile_id": "746599_1746819859336"},
    "Boeing 777F Asia 1":        {"fleet_id": "B07", "simbrief_profile_id": "746599_1746819859336"},
    # B737F BCF  (profile 746599_1761167330749)
    "B737-800 BCF EU 2":         {"fleet_id": "T11", "simbrief_profile_id": "746599_1761167330749"},
    "B737-800 BCF EU 3":         {"fleet_id": "T12", "simbrief_profile_id": "746599_1761167330749"},
    "B737-800 BCF EU 4":         {"fleet_id": "T13", "simbrief_profile_id": "746599_1761167330749"},
    "B737-800 BCF US East 1":    {"fleet_id": "T14", "simbrief_profile_id": "746599_1761167330749"},
    "B737-800 BCF US West 1":    {"fleet_id": "T15", "simbrief_profile_id": "746599_1761167330749"},
    # B737F BDSF  (profile 746599_1761168575251)
    "B737-800 BDSF EU 1":        {"fleet_id": "T21", "simbrief_profile_id": "746599_1761168575251"},
    "B737-800 BDSF EU 5":        {"fleet_id": "T22", "simbrief_profile_id": "746599_1761168575251"},
    # C208 / K100 / RJ1H
    "C208F Caravan NZ-North Island Feeder": {"fleet_id": "C01"},
    "Kodiak 100 NZ-South Postal Route":     {"fleet_id": "K01"},
    "Avro RJ100 QT":             {"fleet_id": "R01", "simbrief_profile_id": "624280_1752678882328"},
}

# ── Helpers ─────────────────────────────────────────────────────────────────

def update_airports_json():
    path = DATA / "airports.json"
    doc  = json.loads(path.read_text(encoding="utf-8"))
    for ap in doc["airports"]:
        icao = ap["icao"]
        if icao in AIRPORT_IDS:
            ap["airport_id"] = AIRPORT_IDS[icao]
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"airports.json updated — {len(AIRPORT_IDS)} airports tagged")


def update_fleet_json():
    path = DATA / "fleet.json"
    doc  = json.loads(path.read_text(encoding="utf-8"))
    matched = 0
    for ac in doc["fleet"]:
        info = FLEET_IDS.get(ac["name"])
        if info:
            ac.update(info)
            matched += 1
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"fleet.json updated — {matched}/{len(doc['fleet'])} aircraft tagged")


def migrate_neo4j():
    gc = GraphClient.get()
    # Airports
    ap_updated = 0
    for icao, aid in AIRPORT_IDS.items():
        r = gc.write(
            "MATCH (a:Airport {icao:$icao}) SET a.airport_id=$aid RETURN count(a) AS n",
            {"icao": icao, "aid": aid},
        )
        ap_updated += r[0]["n"] if r else 0
    print(f"Neo4j: {ap_updated} Airport nodes updated with airport_id")

    # Aircraft
    ac_updated = 0
    for name, info in FLEET_IDS.items():
        params = {"name": name, **info}
        sets = ", ".join(f"a.{k}=${k}" for k in info)
        r = gc.write(
            f"MATCH (a:Aircraft {{name:$name}}) SET {sets} RETURN count(a) AS n",
            params,
        )
        ac_updated += r[0]["n"] if r else 0
    print(f"Neo4j: {ac_updated} Aircraft nodes updated with fleet_id/engine_variant/simbrief_profile_id")
    gc.close()


if __name__ == "__main__":
    update_airports_json()
    update_fleet_json()
    migrate_neo4j()
    print("Done.")
