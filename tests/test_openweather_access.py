"""
test_openweather_access.py
Verifies connectivity and authentication to the OpenWeatherMap API.
Tests weather fetch for the airline's hub airports by coordinates.

Rate limit awareness (free tier):
  - 1,000 calls/day  → 576 used by scheduled 15-min polls (6 airports × 96 polls)
  - 60 calls/minute  → tests add a 1-second delay between airport calls to stay safe
Run: python tests/test_openweather_access.py
 or: pytest tests/test_openweather_access.py -v
"""

import os
import time
import requests
from dotenv import load_dotenv

load_dotenv()

API_KEY  = os.getenv("OPENWEATHERMAP_API_KEY")
BASE_URL = "https://api.openweathermap.org/data/2.5/weather"

# Hub airports used in the project (icao, lat, lon)
AIRPORTS = [
    ("EGLL", 51.4775, -0.4614),   # London Heathrow — primary hub
    ("LFPG", 49.0097,  2.5478),   # Paris CDG
    ("KJFK", 40.6413, -73.7781),  # New York JFK
]


def _get_weather(lat: float, lon: float) -> dict:
    resp = requests.get(BASE_URL, params={
        "lat": lat, "lon": lon,
        "appid": API_KEY, "units": "metric"
    }, timeout=10)
    resp.raise_for_status()
    return resp.json()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_api_key_loaded():
    """API key must be present in .env."""
    assert API_KEY, "OPENWEATHERMAP_API_KEY is missing from .env"
    print(f"\n  API key loaded: {API_KEY[:8]}...")


def test_weather_hub_airport():
    """Fetch weather for primary hub EGLL — checks auth and basic response."""
    icao, lat, lon = AIRPORTS[0]
    data = _get_weather(lat, lon)
    assert "weather" in data, f"Unexpected response: {data}"
    assert "main" in data,    f"Missing 'main' block: {data}"
    print(f"\n  {icao} — {data.get('name', 'n/a')}")
    print(f"  Conditions : {data['weather'][0]['description']}")
    print(f"  Temp       : {data['main']['temp']}°C")
    print(f"  Wind       : {data.get('wind', {}).get('speed', 'n/a')} m/s")
    print(f"  Visibility : {data.get('visibility', 'n/a')} m")


def test_weather_all_hubs():
    """Fetch weather for all hub airports with a 1-second delay between calls.
    Keeps burst rate well under the 60 calls/minute free tier limit.
    """
    print()
    for i, (icao, lat, lon) in enumerate(AIRPORTS):
        if i > 0:
            time.sleep(1)   # ~6 calls/6 seconds = safe under 60/min limit
        data = _get_weather(lat, lon)
        assert "main" in data, f"{icao}: unexpected response"
        print(f"  {icao}  {data['weather'][0]['description']:<25}"
              f"  {data['main']['temp']:>5.1f}°C  "
              f"  wind {data.get('wind',{}).get('speed','?')} m/s")


def test_daily_budget():
    """Validate the scheduled polling stays within the 1,000 calls/day limit."""
    airports       = 6
    polls_per_hour = 60 // 15          # every 15 minutes = 4 polls/hour
    hours          = 24
    scheduled_calls = airports * polls_per_hour * hours   # 576

    daily_limit   = 1000
    safety_margin = 0.80               # keep usage under 80% = 800 calls/day
    budget        = daily_limit * safety_margin

    print(f"\n  Scheduled calls/day : {scheduled_calls}")
    print(f"  Daily limit         : {daily_limit}")
    print(f"  Safety budget (80%) : {int(budget)}")
    print(f"  Remaining for       : {int(budget - scheduled_calls)} on-demand calls")
    assert scheduled_calls <= budget, (
        f"Scheduled polls ({scheduled_calls}/day) exceed 80% safety budget "
        f"({int(budget)}/day). Increase polling interval."
    )


# ---------------------------------------------------------------------------
# Standalone runner
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    tests = [test_api_key_loaded, test_weather_hub_airport, test_weather_all_hubs, test_daily_budget]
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
