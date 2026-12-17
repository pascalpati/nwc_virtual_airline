"""
test_newsky_access.py
Verifies connectivity and authentication to the NewSky Airline Manager API.

Confirmed from apidocs (https://newsky.app/apidocs/api_data.js):
  Base URL : https://newsky.app/api/airline-api
  Auth     : Authorization: Bearer {api_key}
  Active endpoints (flights scope only):
    GET  /flights/ongoing
    POST /flights/recent    body: { dateFrom, dateTo }
    POST /flights/bydate    body: { dateFrom, dateTo }
    GET  /flight/:id

Note: fleet, airports, schedules, pilots scopes are not yet implemented by NewSky.

Run: python tests/test_newsky_access.py
 or: pytest tests/test_newsky_access.py -v
"""

import os
from datetime import datetime, timedelta, timezone
import requests
from dotenv import load_dotenv

load_dotenv()

API_KEY  = os.getenv("NEWSKY_API_KEY")
BASE_URL = os.getenv("NEWSKY_API_BASE_URL", "https://newsky.app/api/airline-api")


def _headers() -> dict:
    return {"Authorization": f"Bearer {API_KEY}"}


def _get(path: str) -> requests.Response:
    return requests.get(f"{BASE_URL}{path}", headers=_headers(), timeout=10)


def _post(path: str, body: dict) -> requests.Response:
    return requests.post(f"{BASE_URL}{path}", headers=_headers(), json=body, timeout=10)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_api_key_loaded():
    """API key must be present in .env."""
    assert API_KEY, "NEWSKY_API_KEY is missing from .env"
    print(f"\n  API key loaded : {API_KEY[:8]}...")
    print(f"  Base URL       : {BASE_URL}")


def test_ongoing_flights():
    """GET /flights/ongoing — active flights right now."""
    resp = _get("/flights/ongoing")
    print(f"\n  GET /flights/ongoing → {resp.status_code}")
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    data = resp.json()
    flights = data if isinstance(data, list) else data.get("flights", [])
    print(f"  Ongoing flights : {len(flights)}")
    for f in flights[:5]:
        print(f"    {f.get('callsign','?')} | {f.get('depIcao','?')} → {f.get('arrIcao','?')} | status: {f.get('status','?')}")


def test_recent_flights():
    """POST /flights/recent — flights from the last 7 days.
    Docs: body { start: ISO date (optional), includeDeleted: bool }
    Returns: { results: [], totalResults: N }
    """
    start = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    resp  = _post("/flights/recent", {"start": start, "includeDeleted": False})
    print(f"\n  POST /flights/recent (start={start}) → {resp.status_code}")
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    data    = resp.json()
    flights = data.get("results", [])
    total   = data.get("totalResults", 0)
    print(f"  Total results : {total}")
    for f in flights[:5]:
        dep = f.get("dep", {}).get("icao", "?")
        arr = f.get("arr", {}).get("icao", "?")
        print(f"    {f.get('flightNumber','?')} | {dep} → {arr} | {f.get('depTime','?')[:10]}")


def test_flights_bydate():
    """POST /flights/bydate — flights within a date range (max 30 days).
    Docs: body { start: ISO date, end: ISO date, skip, count, includeDeleted }
    Returns: { results: [], totalResults: N }
    """
    end   = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    start = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    resp  = _post("/flights/bydate", {"start": start, "end": end, "count": 500})
    print(f"\n  POST /flights/bydate ({start[:10]} → {end[:10]}) → {resp.status_code}")
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    data    = resp.json()
    flights = data.get("results", [])
    total   = data.get("totalResults", 0)
    print(f"  Total results : {total}")
    for f in flights[:5]:
        dep = f.get("dep", {}).get("icao", "?")
        arr = f.get("arr", {}).get("icao", "?")
        ac  = f.get("aircraft", {}).get("airframe", {}).get("icao", "?")
        print(f"    {f.get('flightNumber','?')} | {dep} → {arr} | {ac} | {f.get('depTime','?')[:10]}")


# ---------------------------------------------------------------------------
# Standalone runner
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    tests = [test_api_key_loaded, test_ongoing_flights, test_recent_flights, test_flights_bydate]
    passed, failed = 0, 0
    for t in tests:
        try:
            t()
            print(f"  [PASS] {t.__name__}")
            passed += 1
        except Exception as e:
            print(f"  [FAIL] {t.__name__}: {e}")
            failed += 1
    print(f"\nResults: {passed} passed, {failed} failed")
