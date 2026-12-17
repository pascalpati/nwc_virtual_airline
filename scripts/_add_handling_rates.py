"""
One-shot script: inject handling_rate_usd_per_kg into every airport in airports.json.
Rates are calibrated to real-world SGHA tariffs (JFK, Frankfurt, FCS, Milan Malpensa).
Formula used at runtime: payload_kg * (origin_rate + dest_rate)
"""
import json, pathlib

RATES = {
    # ── UK ──────────────────────────────────────────────────────────────────
    "EGNX": 0.14,   # East Midlands hub (DHL/UPS infrastructure)
    "EGAA": 0.11,   # Belfast – smaller station
    "EGPF": 0.11,   # Glasgow – smaller station
    "EGPH": 0.11,   # Edinburgh – mid-small
    # ── Germany ─────────────────────────────────────────────────────────────
    "EDDP": 0.16,   # Leipzig/Halle – DHL world hub (FCS tariff ≈ €0.155/kg)
    "EDDK": 0.15,   # Cologne Bonn – UPS hub
    "EDDH": 0.13,   # Hamburg – medium cargo station
    # ── Austria ─────────────────────────────────────────────────────────────
    "LOWW": 0.15,   # Vienna – Lufthansa Cargo hub
    # ── France ──────────────────────────────────────────────────────────────
    "LFBO": 0.12,   # Toulouse – mid-size station
    # ── Ireland ─────────────────────────────────────────────────────────────
    "EIDW": 0.13,   # Dublin – main Irish cargo hub
    "EINN": 0.11,   # Shannon – transatlantic tech-stop
    # ── Italy ───────────────────────────────────────────────────────────────
    "LIRF": 0.12,   # Rome Fiumicino – mid cargo volume
    "LICJ": 0.10,   # Palermo – small station, manual-heavy
    # ── Greece ──────────────────────────────────────────────────────────────
    "LGAV": 0.10,   # Athens – lower southern-EU wages
    # ── Scandinavia ─────────────────────────────────────────────────────────
    "ENGM": 0.18,   # Oslo – highest wages in model (NOK premium)
    "EKCH": 0.17,   # Copenhagen – high-wage Scandinavian hub
    "ESSA": 0.16,   # Stockholm – high-wage, busy cargo
    # ── Poland ──────────────────────────────────────────────────────────────
    "EPWA": 0.09,   # Warsaw – low wage base vs. W. Europe
    # ── Portugal ────────────────────────────────────────────────────────────
    "LPPT": 0.10,   # Lisbon – mid southern-EU
    # ── Turkey ──────────────────────────────────────────────────────────────
    "LTFJ": 0.09,   # Istanbul SGC – large volume, low wages
    "LTBJ": 0.08,   # Adnan Menderes – smaller Turkish station
    # ── Canada ──────────────────────────────────────────────────────────────
    "CYYZ": 0.14,   # Toronto Pearson – major international hub
    # ── USA ─────────────────────────────────────────────────────────────────
    "KJFK": 0.19,   # New York JFK – union rates; JFK SGHA ≈ $0.14–0.21/kg
    "KLAX": 0.17,   # Los Angeles – high CA labor costs
    "KSFO": 0.16,   # San Francisco – high CA labor costs
    "KBOS": 0.15,   # Boston Logan – high NE union rates
    "KDFW": 0.13,   # Dallas Fort Worth – major hub, lower TX labor
    "KMSP": 0.13,   # Minneapolis – mid-tier US hub
    "KLAS": 0.12,   # Las Vegas – lower cargo volume
    # ── Australia ───────────────────────────────────────────────────────────
    "YSSY": 0.14,   # Sydney – high AU wages
    # ── New Zealand (main hubs) ──────────────────────────────────────────────
    "NZAA": 0.12,   # Auckland – main NZ hub
    "NZWN": 0.11,   # Wellington – second hub
    "NZCH": 0.11,   # Christchurch – South Island hub
    "NZQN": 0.10,   # Queenstown – tourist hub, smaller cargo
    # ── New Zealand (regional) ───────────────────────────────────────────────
    "NZGS": 0.08,   # Gisborne – small regional
    "NZRO": 0.08,   # Rotorua – small regional
    "NZWR": 0.08,   # Whangarei – small regional
    "NZWS": 0.07,   # Westport – very small, manual-heavy
    "NZTL": 0.07,   # Lake Tekapo – remote strip, fully manual
    "NZMF": 0.07,   # Milford Sound – remote strip, fully manual
    "NZMJ": 0.07,   # Martins Bay – remote airstrip, hand-loaded
    # ── Asia ────────────────────────────────────────────────────────────────
    "VHHH": 0.17,   # Hong Kong – world's busiest cargo; premium charges
    "ZSPD": 0.12,   # Shanghai Pudong – high volume, moderate wages
    "RJTT": 0.16,   # Tokyo Haneda – high wages + automation premium
    "VTBS": 0.10,   # Bangkok Suvarnabhumi – low wages, large volume
}

path = pathlib.Path("data/airports.json")
data = json.loads(path.read_text(encoding="utf-8"))

missing = []
for ap in data["airports"]:
    icao = ap["icao"]
    rate = RATES.get(icao)
    if rate is None:
        missing.append(icao)
        continue
    ap["handling_rate_usd_per_kg"] = rate

if missing:
    print(f"WARNING: no rate defined for: {missing}")
else:
    print(f"All {len(data['airports'])} airports have handling_rate_usd_per_kg")

path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
print("airports.json updated.")
