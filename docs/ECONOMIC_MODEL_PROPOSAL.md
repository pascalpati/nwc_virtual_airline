# NWC Economic Model Proposal
<!-- DO NOT DELETE — future improvement reference -->

## Context
Real-world airline economics balanced for a single-pilot sim flying a few legs per week.
The core tension: real airlines run on a **time clock**, this sim runs on a **flight clock**.
Solution: decouple them via a Sim Calendar.

---

## Sim Calendar

**1 Sim Month = 10 completed flights.**

At 3 flights/week real time → sim month closes in ~3 weeks.
At 5 flights/week → closes in ~2 weeks.
The economy accelerates or slows with activity. Never runs against you while offline.

---

## Three-Statement Model

### 1. Per-Flight P&L *(already exists)*
```
Revenue          = cargo job yields
Fuel             = burn_rate × hours × price/kg
Crew             = hourly rate × block hours
Maintenance      = per-flight-hour reserve
Landing + ATC    = fixed per airport pair
──────────────────────────────────────────
Flight Margin    = Revenue − Direct Costs
```

### 2. Monthly P&L *(triggers every 10 flights)*
```
Gross Profit     = sum of flight margins this sim-month
Aircraft Leases  = fixed per aircraft in the fleet
Staff Overhead   = fixed (ops, dispatch, admin)
──────────────────────────────────────────
Net Profit       = Gross − Leases − Overhead
```

### 3. Balance Sheet *(persistent)*
```
Assets:      Cash, Maintenance Reserves (accrued)
Liabilities: None (leases expense monthly, no debt by default)
Equity:      Starting Capital + cumulative Net Profit
```

---

## Scaled Numbers — Calibrated for Viability

At 10 flights/sim-month with realistic load factors, target 10–20% net margin if operating
well, lose money if not. That's real airline economics.

| Aircraft     | Monthly Lease | Avg Flight Revenue | Flights to break even |
|--------------|--------------|-------------------|-----------------------|
| MD-11F       | $120,000     | $38,000           | ~4 of 10 just covers lease |
| B777F        | $160,000     | $52,000           | ~4 of 10              |
| B737-800F    | $45,000      | $18,000           | ~3 of 10              |
| Avro RJ100   | $18,000      | $8,000            | ~3 of 10              |

Staff overhead (shared across fleet): ~$30,000/sim-month flat.

---

## Meaningful Pressure Points

**Lease obligation creates a floor.**
Parking an MD-11 for two sim-months costs $240,000. If cash drops below 1 sim-month of
obligations, the UI flags it. Not bankruptcy — pressure to fly.

**Load factor matters.**
A half-empty MD-11 still burns ~$18,000 in fuel. Direct costs don't care about payload.
A 40% load factor flight can be margin-negative even with positive cargo revenue.

**Route selection becomes strategic.**
Long-haul intercontinental yields are higher but rare. Short EU hops are frequent but thin.
A profitable network needs a mix — like a real airline.

**Fleet composition costs money.**
Every aircraft burns lease regardless of flying. Grounding an aircraft (setting status
inactive) can freeze its lease mid-sim-month as a deliberate game mechanic.

---

## Starting Position

| Item                 | Value                                              |
|----------------------|----------------------------------------------------|
| Starting cash        | $2,000,000                                         |
| Fleet                | As currently seeded in Neo4j                       |
| Lease obligations    | Begin on first flight (first sim-month opens then) |
| Maintenance reserve  | Accrues per flight hour, held as restricted cash   |

Starting capital covers ~8–10 sim-months of lease obligations before the airline must be
self-funding. Enough runway to learn the network, finite enough to matter.

---

## Required Codebase Changes

| Component | Change |
|-----------|--------|
| Neo4j | `Airline` singleton node: `cash`, `sim_month`, `flight_count_this_month`, `maintenance_reserve` |
| Neo4j | `monthly_lease_usd` property on each `AircraftNode` |
| `simbrief_record` endpoint | After recording: increment flight counter, check if sim-month closes, run monthly settlement if so |
| New `src/tools/ledger.py` | Debit/credit functions, monthly P&L roll-up |
| `/api/economics` | Returns balance sheet snapshot, current sim-month P&L, cash position |
| Map UI | Small persistent panel: cash, sim-month progress (e.g. "7/10 flights"), net margin this month |
