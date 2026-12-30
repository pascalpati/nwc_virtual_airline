# NWC company economy — design

Status: design, tested by simulation (2026-12-19). Not yet wired into the
cargo Lambda, planning agent, Neo4j or Newsky.

- Parameters: `data/economy.json`
- Engine: `src/economy/engine.py`
- Simulated players: `src/economy/policies.py`
- Stress test: `python visualisation/economy_sim.py --open`

## 1. Principles

1. **One aircraft exists at a time.** Each time you fly, you choose one
   aircraft from the fleet. Only that one exists for the session. The
   others cost nothing and do nothing.
2. **Time runs on your flying.** One company day passes per flying session.
   Between sessions the company is frozen: no costs, no expiring cargo, no
   market movement. Flying a few times a week is never punished for real
   life.
3. **The company has a balance sheet** (cash, money owed by customers, a
   credit line) that persists from session to session. It can go bankrupt.
4. **Pressure comes from decisions, not from waiting.** Which aircraft,
   where it is, which cargo, whether to position, whether to take a
   charter. Careful play earns a modest margin. Careless play, or a long
   slump with thin cash, ends the company.
5. **Cargo airliners only:** the 777F, MD-11F, 737-800BCF and RJ100QT
   types from `data/fleet.json`.
6. **Real-world shaped, single-person sized.** The company is shaped like
   a real charter cargo business (hired aircraft, upfront costs, slow-paying
   customers, commission, thin margins), scaled so one owner-pilot can run it.

## 2. Back story

**New Wave Cargo** is a charter cargo airline founded by you, a former line
captain. NWC holds an air operator certificate, a sales network and a cargo
handling agreement at every airport in the network, but **owns no
aircraft**.

**The partner pool.** NWC has a *power-by-the-hour master agreement* with a
group of partner operators. Their 25 freighters in `fleet.json` fly in NWC
colours under a branding deal. NWC hires them per mission on **ad-hoc ACMI**
terms: the partner provides the aircraft, crew, maintenance and insurance;
NWC pays per block hour and covers fuel, landing, handling and air-traffic
charges itself, like a real cargo charter operator. Between NWC missions the
partners have no other work for these airframes. Many are older freighters
the market had parked. So each aircraft **stays where NWC last left it**.

**You.** You are the owner and the captain. You fly every NWC mission
yourself with a partner first officer, which earns a small captain discount
on the hire. The company is you, a sales agent paid on commission, a small
operations-control desk (dispatch and flight following), the operator's
licence and compliance, and outsourced accounting, insurance and handling
contracts. Since 2026-12-23 these cost nothing per session: the user
dropped the daily overhead.

**Where the aircraft start.** Each pool aircraft starts at the airport in
`fleet.json` (`station_icao`), chosen by `visualisation/placement_study.py`
so the fleet is spread over the places where each type earns most:
MD-11s at the long-haul hubs (Hong Kong, Sydney, Brisbane, New York, Dallas,
Dubai, Bogotá, Leipzig, San Francisco, Auckland), 777Fs at Shanghai,
Singapore, Tokyo, Los Angeles, Johannesburg, Leipzig and East Midlands,
737s near the La Paz charters (Bogotá, Quito) and in New Zealand, Turkey,
Poland and Spain, and the RJ100 at Athens for the Greek mail.

**Customers.**
- **Forwarders** book consolidated loads per kilo. These are the cargo
  jobs. They pay 3 company days after delivery.
- **Charter customers** call when they need a whole aircraft:
  - The **Bolivian Ministry of Health** charters a 737 for its Andean
    medical airlift. Regular carriers won't operate at La Paz, where
    altitude cuts the payload. This is the best-paying work NWC gets.
  - The **Greek postal service** tenders island mail flights out of Athens.
    They are steady but barely profitable; NWC won the tender on price.
- **Faroe salmon exporters** pay a premium for fast, cold-chain uplift out
  of Vágar.

**So, do you hire each aircraft per flight?** You hire it **per session**:
one hire covers all the legs you fly that session, positioning included.
The hire is paid up front for the expected block hours, with a minimum
billing (for example 4 block hours for a 777F), so a short hop in a big
aircraft is expensive.

## 3. Rules

### 3.1 A session (one company day)

**On the dispatch board a day is always open** (2026-12-28): it ends by
itself when a mission is finished or abandoned, and the next one starts at
once with new cargo. "Skip to next day" moves on without flying (−0.5
reputation); "Next day" does so partway through a mission, for example at
the 14-hour limit. Nothing changes while you are away.

At the start of the session:
1. Customers' payments that have fallen due arrive. The sales commission
   (5% of revenue) is paid out of them.
2. Opening a session is free (no overhead since 2026-12-23).
3. If cash is negative, a day's overdraft interest is charged (12% a year).
4. The market rate index and the fuel price index each take one random
   step.
5. Expired cargo and expired charter offers disappear. Missing a charter
   costs nothing: you will miss many, and the customer simply asks again later.
6. New cargo jobs appear at each airport, as often and as heavy as its real
   yearly tonnage suggests (`market.airport_size`; the jobs themselves come
   from `src/tools/cargo_job_tool.py`). A higher **market share** brings more.
7. A charter offer may pop up.
8. **Bankruptcy:** if cash is below minus the credit line, the company is
   bankrupt.

Then you fly:

9. Choose **one available aircraft**. It starts wherever it was left.
10. A mission has up to **3 legs**, positioning legs included (for example:
    position, then two cargo legs; or a charter with its positioning leg).
    On the dispatch board you **accept** it and fly it **leg by leg, over
    as many sessions as you like** (2026-12-20): the legs flown in one
    session add up to at most **14 block hours**, and no single leg may be
    longer. The simulated players still fly a whole mission in one session,
    within 14 block hours. A leg is either:
    - a **revenue leg** on a scheduled route (`data/routes.json`) that
      allows the aircraft type, carrying the jobs you pick, within the
      payload-range and airport weight limits; or
    - a **positioning (ferry) leg** to any airport within ferry range, empty.
11. Each leg is settled when it is flown: NWC pays that leg's **hire + fuel
    + fees + cargo insurance** that day (fuel at that day's price). Its
    revenue becomes money owed, payable 3 days later. You can't accept a
    mission, or fly a leg, if paying would take cash below minus the credit
    line (less the reserve). The hire's minimum block hours apply to the
    whole mission, topped up after its last leg.
12. **Accepting freezes the cargo:** its jobs leave the market, their price
    is locked at the market index of the day you accept, and they don't
    expire. Between sessions the aircraft waits where it landed **at no
    cost**. Only one
    mission is open at a time.
13. **Abandoning** a mission: cargo already delivered is paid; the rest goes
    back to the market, and reputation drops as for a skipped session
    (−0.5). The day ends and the next begins.
14. The aircraft stays at the last destination. Its hours count toward its
    next maintenance check, which starts after the mission's last leg.

### 3.2 Money

| Item | Rule | Share of revenue for the casual player (normal market) |
|---|---|---|
| Revenue: cargo jobs | Job price × market index, paid after 3 days | 100% |
| Revenue: charters | Fixed quote, paid after 3 days | (included) |
| Aircraft hire | Rate × max(block hours, minimum) × 0.95 captain discount, paid up front | 35.5% |
| Fuel | Burn × block hours × departure fuel price × fuel index | 27% |
| Landing, handling, air-traffic charges | Existing airport fee model | 20% |
| Sales commission | 5% of revenue, when the customer pays | 4.4% |
| Daily overhead | None since 2026-12-23 (was $5,000 when these shares were measured) | ~9% |
| Cargo insurance | 0.3% of revenue | 0.3% |
| Overdraft interest | 12% a year on negative cash | ~0% |
| **Net** | | **≈ +8%** |

**Hire rates** (`data/economy.json` → `hire`):

| Type | $ per block hour | Minimum billed | NWC's own cost per block hour, for reference |
|---|---|---|---|
| B772F | 20,000 | 4.0 h | ~7,600 |
| MD11F | 14,000 | 3.0 h | ~5,300 |
| B738F | 5,000 | 1.5 h | ~3,300 |
| RJ1HQT | 4,000 | 1.5 h | ~2,000 |

Set on 2026-12-30 (were 13,500 / 9,700 / 3,600 / 3,100). The 777F and 737 are
at the bottom of a broker's 2026 range; the MD-11F and RJ100 are estimates in
proportion. See "Prices from one date" in section 3.3.

**Company finance:** starting capital $1.0M, a $0.5M credit line at 12%,
and customers paying in 3 company days. Because hire and fuel are paid up
front and customers pay later, a run of big flights can push cash below
zero even while the company is profitable. That's working-capital pressure,
as in real airlines.

### 3.3 Market

- **NWC sees only part of the market:** 15% of the network's cargo at
  reputation 50 on normal difficulty (easy 20%, hard 12%), plus 0.3 points per reputation point above 50 (or less
  below it).
- **Rate index:** a mean-reverting random walk around 1.0 (±3% a day). All
  per-kg revenue is multiplied by it.
  - **Slump scenario:** mean 0.8, like 2023.
  - **Boom scenario:** mean 1.2, like 2021.
- **Fuel index:** a mean-reverting random walk around 1.0 (±2% a day),
  multiplying the airport fuel prices.
- **Prices from one date** (2026-12-30): fuel, cargo rates and hire were from
  different years and now all reflect late 2026 (`docs/realism_report.md`).
  - **Fuel** (`fuel_price_usd_per_kg` in `data/airports.json`): scaled by
    region to IATA's prices of 18 December, keeping the differences between
    airports. Typical $/kg: Europe 1.40 → 1.02, North America 1.12 → 0.96,
    Middle East 0.95 → 0.87, Africa 1.30 → 1.03, South America 1.25 → 1.07.
    Asia 1.15 → 0.98 and Oceania 1.53 → 1.02 are estimates.
  - **Cargo rates** (`src/tools/flight_calculator.py`): Asia to North America
    +24%, Asia to Europe +20%, transatlantic +10%, from October 2026 spot
    rates; into Asia +10% and every other lane +15% are estimates.
  - **Short trips** within a region: +$0.20 per kg more up to 500 km, fading
    to nothing at 2,000 km (US and Europe: 0.94 → 1.14 at 500 km, 1.22 → 1.35
    at 1,000 km). Minimum hire and handling make a full short 737 flight cost
    about $0.84 per kg, so plain cargo hardly paid before. An estimate.
  - Change the three together: fuel and rates alone make the game too easy,
    hire alone makes widebodies lose money.
- **The rest of the cargo model stays as it is:** per-kg yields (directional
  rates, cargo-type premiums, seasons, demand), payload-range and airport
  weight limits.

- **Urgent express for the RJ100** (`market.urgent_express`, 2026-12-28):
  batches of 2–5 shipments of 0.8–3 t between East Midlands and Edinburgh,
  Glasgow, Belfast, Dublin and Shannon, at 1.8 times the normal express
  price. A batch appears on about 10% of days per route and direction. An
  RJ100 flight costs about $1.50 per kg there and normal express pays about
  $1.02, so without the premium it never pays. The 737 may carry it too.

### 3.4 Charters (pop-ups)

- **How often:** each company day there's a chance of a new offer
  (`charters.offers`). Bolivian Ministry of Health: 6% per day. Greek post:
  5% per day. Higher reputation makes offers more frequent (0.5× to 1.5×).
  Only one open offer per customer at a time.
- **What's offered:** a round trip, such as Bogotá → La Paz → Bogotá or
  Athens → Mykonos → Athens. It's valid for 5 company days.
- **Price:** fixed when offered. It covers the expected hire, fuel and fees,
  including positioning from the nearest suitable aircraft, plus the
  customer's margin (Bolivia 22%, Greece 8%) and the commission. A charter
  pays well if you take it while a suitable aircraft is nearby. If the
  aircraft has since moved away, positioning eats the margin.
- **Reputation:** flying a charter gives +3. Letting it expire costs nothing.

### 3.5 Reputation (0–100, start 50)

Reputation is what customers and partner operators think of NWC. It has
two sources: **business** (do you deliver and take the work offered) and
**flying** (how you fly the partners' aircraft and the customers' cargo).

**Business (in the engine now):**
- **Gains:** +0.15 per job delivered, +3 per charter flown.
- **Losses:** −0.5 for a session with no flight. Missed charters cost nothing.
- **Drift:** it moves 2% back toward 50 every company day.

**Update 2026-12-24:** a 0–100 version of this score is on trial, see
`docs/pilot_scoring.md`; its rules are in `data/pilot_rules.json` and on the
board at `/rules`. After the trial it replaces the table below.

**Flying (planned, from the flight listener in Task 14):** each flight
gets a quality score from 0 to 10. The checks and thresholds follow
Newsky's published rating system
(https://wiki.newsky.app/en/flight/rating-system), so NWC's score and
Newsky's should agree; NWC adds only the company checks at the end.

| Check (as Newsky) | Good | Penalised |
|---|---|---|
| Touchdown force | 1.05–1.40 g (1.50 in challenging conditions*) | <1.05 g "greased" (floats, long landing); 1.40–1.70 average; 1.70–2.00 uncomfortable; 2.00–2.20 hard; 2.20–2.50 bad; >2.50 terrible |
| Stable approach | below 400 ft (large) / 300 ft (medium) above the runway: bank <20°, sink 0–1,500 fpm, landing configuration | unstable approach |
| Late configuration | flaps and gear set by 500 ft | any change below it |
| Touchdown point | 20–80% of the touchdown zone | long or short landing |
| Centreline | within 4 m (8 m challenging*) | off centreline; runway excursion |
| Gear after lift-off | up within 15 s | gear left down |
| Runway exit | under 50 kt (20 kt on 90° turn-offs) | vacating too fast |
| Lights | NAV when moving, beacon when engines run, strobes airborne, landing lights off above 10,000 ft | each breach |
| Altimeter | QNH ±2 hPa on take-off/landing, 1013 above transition | wrong setting |
| Stall / overspeed | none (overspeed: 30 s tolerance) | every second beyond |
| G in flight | 0–2.0 g | outside range |
| Weights and wind | within MTOW, MLW and the type's crosswind/tailwind limits | exceeded |
| Fuel at landing | at least 25 min / 90% of planned reserve | low reserves |
| Tail or wing strike | none | strike |
| **NWC: payload** | loaded weight matches the manifest, zero-fuel weight constant in the air | mismatch voids the leg's revenue |
| **NWC: arrival** | at the planned airport | diversion: the cargo is late and revenue is cut |

\* Challenging: crosswind ≥10 kt, headwind ≥15 kt, or a wet, snowy or icy
runway.

**What NWC does not copy from Newsky:**
- **Departure time.** Newsky penalises leaving more than 15 minutes from
  schedule. NWC runs on company time, so there's no clock to be late for.
- **Time acceleration.** You use sim rate. NWC bills hire and fuel on
  **sim-time** block hours, so acceleration neither saves nor costs money
  and isn't penalised. (In Newsky, the NWC airline SOP should allow time
  acceleration, otherwise Newsky cuts revenue.)

**Consequences:**
- Reputation change per revenue leg: (score − 7) / 2, so a clean flight
  (9) gives +1 and a poor one (3) costs −2.
- Over 2.2 g (Newsky's damage threshold) the aircraft is grounded for a
  2-day inspection and the partner bills a damage charge.
- Crash (Newsky's definition: over 3 g or 2,000 fpm, bank over 20°, pitch
  over 20° up or nose-wheel first): the hire ends with a $1M charge, as in
  Newsky, and −20 reputation.
- Declared emergency (squawk 7700): no score, as in Newsky; the session's
  costs are still paid, but there's no reputation effect.
- **What it affects:** market share, how often charters are offered, and
  later the partner's hire rate. A low average adds a surcharge; a high one
  earns a discount on top of the captain discount.

### 3.6 Maintenance

Each pool aircraft goes into a check after a set number of hours flown for
NWC: 777F 600, MD-11 550, 737 500, RJ 450. It's then unavailable for 3
company days. The cost is part of the hire rate.

## 4. Simulation

`visualisation/economy_sim.py` plays the economy with seven simulated
players. Each runs 20 seeds × 156 sessions (a year at three sessions a
week), in three markets.

| Player | Plays like |
|---|---|
| smart | the best option anywhere, positioning included, up to 2 legs |
| casual | closest to you, see 4.1 |
| planner | one leg per session; may spend a session positioning for better cargo |
| favourite | mostly the 737 wherever it is, never positions |
| smart_1 | one leg per session from wherever aircraft are, never positions |
| widebody | only the 777F |
| careless | a random aircraft each time |

### 4.1 The casual player

The casual player is the reference for you: a few sessions a week, not
optimising every choice. Its profile is in `data/economy.json`
(`players.casual`):

1. **Time decides the session.** 60% are weekday evenings: one leg of up
   to 4.5 block hours (a revenue leg, a charter that fits, or a
   positioning flight). 40% are weekends: up to two legs and 10 hours,
   positioning included.
2. **Plans positioning.** A ferry flight is scored by what the aircraft
   could earn from there next session, at 60% (the cargo may be gone). It
   also positions toward an open charter, so an evening can set up a
   weekend La Paz run.
3. **Loves charters.** A profitable charter scores 50% above its profit.
4. **Careful in debt.** While in the credit line it hires a 777F or MD-11
   only for a revenue mission with at least a 15% margin.
5. **Good enough, not perfect.** It picks at random among the top three
   options that score at least 85% of the best.

It earns about 8% in a normal market (medians move 2–3 points between runs
as random cargo changes), a little below the smart player. About 1 year in
10 it loses money even in a normal market. It flies about 15 of 18
charters offered.

**Results, one year, $1.0M start** (median of 20 runs; net = change in
equity; normal difficulty, 15 % market share; after the 2026-12-23 change:
no overhead, customers pay after 3 days, $25,000 cash reserve):

| Market | Player | Bankrupt | Net (median) | Margin |
|---|---|---|---|---|
| normal | smart | 0/20 | +$5.20M | +24.4% |
| normal | planner | 0/20 | +$3.97M | +25.8% |
| normal | casual | 0/20 | +$3.17M | +22.7% |
| normal | smart_1 | 0/20 | +$3.28M | +20.2% |
| normal | favourite | 0/20 | +$1.98M | +24.0% |
| normal | widebody | 0/20 | −$0.80M | −3.1% |
| normal | careless | 0/20 | −$0.48M | −3.0% |
| slump | smart | 0/20 | +$2.13M | +15.6% |
| slump | casual | 0/20 | +$1.05M | +11.0% |
| slump | planner | 0/20 | +$1.61M | +14.3% |
| slump | favourite | 0/20 | +$0.73M | +14.2% |
| slump | smart_1 | 0/20 | +$0.87M | +6.9% |
| slump | widebody | 0/20 | −$1.44M | −29% |
| slump | careless | 0/20 | −$1.47M | −25% |
| boom | smart | 0/20 | +$8.89M | +30.6% |
| boom | casual | 0/20 | +$5.61M | +30.0% |
| boom | planner | 0/20 | +$7.25M | +32.6% |

**Results since 2026-12-30** (hold volume limit, prices from one date, higher
short-trip rates, cargo by airport size; same method, no bankruptcies in any case):

| Player | Normal | Slump | Boom |
|---|---|---|---|
| smart | +$9.38M, 29.1% | 22.8% | 35.9% |
| planner | +$6.12M, 30.0% | 22.0% | 35.5% |
| casual | +$6.76M, 29.4% | 23.4% | 35.8% |
| smart_1 | +$5.71M, 26.0% | 17.8% | 34.9% |
| widebody | +$3.20M, 8.8% | −12.4% | 22.7% |
| favourite | +$4.16M, 33.7% | 21.6% | 40.0% |
| careless | −$0.17M, −0.9% | −19.2% | 13.2% |

Per day (10 companies × 30 days): 2 or more paying flights on 92% of days,
none on 2%, best option $57,500 (median).

**What the player sees each session** (`visualisation/daily_options.py`,
5 companies x 30 days): a typical day has 2 profitable runs or charters
where an aircraft stands, and 1 more that pays after bringing an aircraft
there. 1 day in 10 has neither. Trips of several runs come on top.

**The 2026-12-23 change (user's decisions).** It replaces the overhead and
cash reserve of the 2026-12-20 retune below.
- **No charge for opening a session** (was $10,000). This alone is worth
  about $1.56M over a year of 156 sessions.
- **Customers pay after 3 company days** (was 14). Money already owed in an
  older save moves to 3 days as well.
- **Cash reserve** is now a fixed $25,000 of the credit line
  (`company.cash_reserve_usd`), since it can no longer follow the overhead.
- **The board lists single cargo runs only** (and charters, as the customer
  offers them). A run without an aircraft of its type at the airport has a
  grey badge, the run's own profit, and the total with the best aircraft
  brought there. The player builds trips of up to 3 legs from the runs; a leg
  to get to the next run is added when needed, with that route's cargo if
  there is any.
- **Effect:** the game is clearly easier. Careful play earns 20–26 % instead
  of 10–17 %, and no simulated player went bankrupt, not even the careless
  one. `market.rate_factor` 0.92 would take back part of it (casual player
  about $3.2M → $2.1M in an 8-run test), at the cost of fewer green options.

**The 2026-12-20 retune.** Playing the board showed mostly red options: with
a 12–15 % market share each route held about one shipment at a time, so
aircraft flew about half full and short-notice hire could not pay. Changes:
- **Consolidation** (`market.consolidation` = 4, since 2026-12-30: 3): NWC wins a route's cargo
  as a block of 1–7 shipments (mean 4), the way forwarders consolidate. The
  same cargo on average, in fewer and fuller loads (load factor about 55 %
  → 70 %).
- **Airport size** (`market.airport_size`, 2026-12-30, user's decision): an
  airport's real yearly tonnage (`annual_cargo_tonnes`) sets how often it
  offers cargo, as it already did for the weight of each shipment. Before,
  the chance was per route, so Shanghai (3.8M t, 3 routes) had cargo on 43 %
  of days and Zagreb (9,000 t) on 25 %; now 96 % and 18 %. Batches grow with
  the square root of the tonnage: strict proportion would give Shanghai 400
  times Zagreb's cargo and leave the small airports empty. The hub counts
  double. Batches went from a mean of 4 shipments to 3.
- **Best load:** a leg loads the combination of jobs that pays most within
  the payload limit, not the best price per kg first.
- **Hold volume** (2026-12-30): a leg is limited by weight or by hold volume,
  whichever fills first (`max_cargo_volume_m3` in `data/fleet.json`: 777F
  653 m³, MD-11F 530, 737 185, RJ100 88). Before, 19–31 % of loaded flights
  would not have fitted. When space is short the loader tries orders from
  best pay per kg to best pay per m³, so dense and light cargo are mixed. The
  card shows both, and says so when the hold is full.
- **Splitting** (`market.split`, added 2026-12-28): a shipment may be spread
  over several flights in pieces of at least 1 t, as forwarders do; what is
  left stays on offer until the shipment's own expiry day. Before, about 14 %
  of shipments were heavier than any aircraft allowed on their route. Outsize
  cargo always travels whole. A rush shipment (2–3 times the normal rate)
  keeps its premium only when all of it goes on one flight; split, it pays the
  normal rate. A piece counts for its share of a delivered shipment in the
  reputation. Two flights of the same route in one trip can share a shipment.
- **737 cargo limit** (2026-12-30): 20,096 kg, not the 23,099 kg its weights
  allow, because that is the most the PMDG 737-800BCF loads from a SimBrief
  plan. It is `max_cargo_weight_kg` in `data/fleet.json`; the weights
  themselves stay equal to SimBrief's.
- **Overhead** $5,000 → $10,000 a day, to keep the yearly result for
  careful play near 10–17 %. Overhead is not part of any option's profit,
  so it trims the year without turning options red (lowering cargo rates
  did, so `market.rate_factor` stays 1.0).
- **Cash reserve** (`company.cash_reserve_days` = 14): a flight must leave
  14 days of overhead within the credit line. Fuller loads cost more up
  front while customers pay after 14 days; without the reserve the smart
  player went bankrupt in 2–4 of 8 runs while worth $1.5M.
- **Difficulty** sets the market share at the start: easy 20 %, normal
  15 %, hard 12 %. **Warm-up:** two cargo-only days run before day 1.

**Start positions matter.** With the original bases (many aircraft parked
where no route allowed their type) and $2,000 overhead, the casual player
made about +$0.26M a year; moving the aircraft to the study's positions
raised that to about +$1.1M, so the overhead was raised to $5,000 to keep
the pressure.

**What this shows** (observations from the first tuning, December 2026; the
table above has the current figures):
- **Decisions matter more than skill at any single flight.** A player who
  flies one leg from wherever the aircraft happen to be only breaks even in
  a normal year and is the first to go bankrupt in a slump (8 in 20).
  Planning positioning and choosing well earns 7–11%.
- **Big aircraft punish greed.** Flying only the 777F fills it about 24%
  and goes bankrupt every time. Widebodies pay only when the cargo is there.
- **Sticking to one type costs money.** The 737-only player barely breaks
  even. Short-haul per-kg cargo is weak, as in reality (trucks win under
  about 800 nm).
- **The market cycle matters.** Good play earns about 8–11% in a normal
  year and 17–19% in a boom, but loses 5–10% in a slump. Thin cash plus a
  long slump can end the company.
- **Charters are a welcome but small bonus.** About 18 a year are offered
  and nearly all are flown. A La Paz charter typically earns $11–21k, a
  Greek mail run about $0–2.5k.
- **Cash runs tight even when profitable.** The best players dip into the
  credit line, because hire is paid up front and customers pay later.

## 5. Calibration knobs

All in `data/economy.json`. Re-run the stress test after changing any.

| To make the economy… | Change |
|---|---|
| harder for everyone | `market.share_base` ↓, `hire` rates ↑ |
| harder on short sessions | `company.overhead_usd_per_day` ↑, `min_bh` ↑ |
| tighter on cash, not profit | `company.receivable_days` ↑, `credit_line_usd` ↓, `start_capital_usd` ↓ |
| more volatile | `market.index_sigma_daily` ↑, `index_reversion_daily` ↓ |
| more charters | `charters.offers.*.prob_per_day` ↑ |

## 6. What remains to design or build

1. **The player loop (built).** `visualisation/dispatch_board.py` is a
   local dispatch board: start a session, see where each aircraft is and
   what it could earn, pick a ranked mission or your own legs, then fly.
   Each leg needs a SimBrief plan and a release before it is flown.
2. **Settling flights (built, first real flights still to come).** ACARS
   (`acars/`, docs/acars_design.md) records the flight; the filed report's
   block time and fuel replace the estimates. A flight ACARS missed is
   filed by hand.
3. **Persistence (built):** `src/economy/state.py` saves the whole company
   (cash, money owed, reputation, aircraft positions and hours, open jobs
   and charters, ledger, random streams) to `data/company/nwc_company.json`
   after every change. Neo4j can come later.
4. **Reputation from flying quality:** a SimConnect flight listener for
   MSFS 2024, an improved ACARS (Task 14), records each flight and scores
   it with Newsky's rules plus NWC's own checks (section 3.5). Its flight
   log also settles the session, replacing hand entry.
5. **The planning agent becomes the dispatcher.** It suggests the best
   aircraft and legs for the session, including positioning ideas, instead
   of scheduling a whole fleet.
6. **Re-scope the cloud pieces:** cargo generation runs per company day,
   not on an EventBridge clock; job expiry uses company time; per-aircraft
   home bases become starting positions only.
7. **Later ideas:** fuel hedging, longer contracts that commit sessions,
   buying an aircraft outright (lower hourly cost, capital tied up), events
   such as an aircraft grounded for repairs or a customer default.
