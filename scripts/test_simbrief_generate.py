"""
Test SimBrief dispatch URL generation and OFP fetch for KSFO→KDFW (MD-11 US 1).

Usage:
  python scripts/test_simbrief_generate.py          # print URL
  python scripts/test_simbrief_generate.py --fetch  # fetch the saved OFP
"""
import sys
sys.path.insert(0, ".")
from dotenv import load_dotenv
load_dotenv()

from src.integrations.navigraph_auth import NavigraphAuth
from src.integrations.simbrief_client import build_dispatch_url, fetch_ofp
from src.knowledge_graph.graph_client import GraphClient

ORIG     = "KSFO"
DEST     = "KDFW"
AIRCRAFT = "MD-11 US 1"
CARGO_KG = 25000

gc = GraphClient.get()
url, ids = build_dispatch_url(ORIG, DEST, AIRCRAFT, CARGO_KG, gc)
gc.close()

print("=" * 55)
print(f"  Route      : {ORIG} → {DEST}")
print(f"  Flight No  : NWC{ids['fltnum']}")
print(f"  Callsign   : {ids['callsign']}")
print(f"  Static ID  : {ids['static_id']}")
print(f"  SB Profile : {ids['simbrief_profile_id']}")
print(f"  Cargo      : {CARGO_KG:,} kg")
print("=" * 55)
print(f"\nDispatch URL:\n{url}\n")

if "--fetch" in sys.argv:
    auth = NavigraphAuth.from_secrets()
    data = fetch_ofp(ids["static_id"], auth)

    g     = data.get("general", {})
    f     = data.get("fuel", {})
    files = data.get("files", {})
    pdf   = ((files.get("pdf") or {}).get("link")
             or files.get("pdf") or files.get("html"))

    print(f"  Request ID : {data.get('params', {}).get('request_id')}")
    print(f"  Static ID  : {data.get('params', {}).get('static_id')}")
    print(f"  Route      : {g.get('route')}")
    print(f"  Block fuel : {f.get('plan_ramp')} kg")
    print(f"  Trip fuel  : {f.get('enroute_burn')} kg")
    print(f"  ZFW        : {g.get('zfw')} kg")
    print(f"  TOW        : {g.get('tow')} kg")
    print(f"  Est time   : {g.get('ete')}")
    print(f"  OFP PDF    : {pdf}")
else:
    print("Generate the plan in SimBrief, then re-run with --fetch.")
