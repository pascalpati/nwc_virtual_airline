"""Fetch /api/routes from EC2 and summarise."""
import urllib.request, json, sys

url = "http://18.175.59.15/api/routes"
print(f"Fetching {url} ...")
try:
    with urllib.request.urlopen(url, timeout=30) as r:
        data = json.loads(r.read())
except Exception as e:
    print(f"HTTP error: {e}")
    sys.exit(1)

print(f"Total routes returned: {len(data)}")
for r in data:
    rev  = r.get('revenue') or 0
    prof = r.get('profit') or 0
    note = r.get('note') or r.get('error') or ''
    print(f"  {r.get('frm')}->{r.get('to')}  rev=${rev:>10,.0f}  profit=${prof:>10,.0f}  {note}")
