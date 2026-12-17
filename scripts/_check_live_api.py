"""Quick live check of the deployed API route economics."""
import requests, sys

try:
    resp = requests.get("http://routes.nwc.newwave-va.uk/api/routes", timeout=30)
    resp.raise_for_status()
except Exception as e:
    print(f"ERROR: {e}")
    sys.exit(1)

data = resp.json()
routes = [r for r in data if r.get('revenue') is not None]
print(f"Total routes with revenue: {len(routes)}")
print()

top = sorted(routes, key=lambda r: r['revenue'], reverse=True)[:10]
print("Top 10 by revenue:")
print(f"  {'Route':<14} {'Rev $':>10}  {'Margin':>8}  {'Payload kg':>12}")
print("  " + "-" * 52)
for r in top:
    route = f"{r['frm']}->{r['to']}"
    print(f"  {route:<14} ${r['revenue']:>9,.0f}  {r['margin_pct']:>7.1f}%  {r.get('payload_kg', 0):>12,.0f}")

print()
# Sample ESSA->LTFJ if present
essa = [r for r in routes if r['frm'] == 'ESSA' and r['to'] == 'LTFJ']
if essa:
    r = essa[0]
    print(f"ESSA->LTFJ: rev=${r['revenue']:,.0f}  margin={r['margin_pct']:.1f}%  payload={r.get('payload_kg',0):,.0f} kg  yield=${r['revenue']/r.get('payload_kg',1):.2f}/kg")
else:
    print("ESSA->LTFJ: not in API response")

# Loss-making routes
loss = [r for r in routes if r['margin_pct'] < 0]
print(f"\nLoss-making routes: {len(loss)}/{len(routes)}")
