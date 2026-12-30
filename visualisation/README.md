# Visualisation

`local_map.py` draws one simulated cargo cycle and its flight plan on a map,
without Neo4j, Bedrock or AWS. It reads `data/*.json`, generates jobs with
the same generators the cargo Lambda uses, prices every scheduled route for
every allowed aircraft type with the planning agent's economics, and lets
each aircraft fly its best leg from its base.

```powershell
.venv\Scripts\python -I visualisation\local_map.py --date 2025-07-15 --seed 42 --open
```

- `--date` — cycle date (season, weekday and airport temperatures follow it); default now
- `--seed` — repeat the same random cycle; omit for a fresh one
- `--open` — open the page in your default browser

Output: `visualisation/output/local_map.html` (git-ignored). The page loads
Leaflet and the Esri basemap from the internet. In the Claude desktop app's
browser pane, local files cannot load them, so use the `local-map` preview
server in `.claude/launch.json`, which serves `visualisation/output/`.

On the map:
- Thin lines: every scheduled route at its best aircraft type. Colour shows
  margin (green ≥30%, lime ≥15%, amber <15%, red loss, purple dashed
  contract); width shows load.
- Bold lines: planned flights, one per aircraft. A loss-making leg is flown
  only as a backhaul toward the aircraft's home base.
- Circles: airports sized by cargo waiting; a white ring means aircraft are
  based there.

## Dispatch board

`dispatch_board.py` is the game's control room (todo 13.2–13.3). It loads the
saved company from `data/company/nwc_company.json` (git-ignored; created on
first run) and serves a map at http://127.0.0.1:8766.

```powershell
.venv\Scripts\python -I visualisation\dispatch_board.py --open
```

- `--new --seed 7` — start a new company. If the save file already holds a
  company, the board shows its day, cash and equity and asks you to type
  `yes` before replacing it (`--yes` skips the question)
- Backups: each save keeps at most two, next to it: `.bak` is the save
  before the last action; `.replaced.bak` is the company the last `--new`
  replaced (one slot, so a second replacement overwrites it)
- `--difficulty easy|normal|hard` (with `--new`) — NWC's share of the cargo
  market: 20 %, 15 % (default) or 12 %; the company keeps it in its save
- `--save path` — use another save file
- `--name NWC_Test` — show another name in the title ("NWC_Test — dispatch board"),
  so a test board on a copied save is easy to tell apart
- In the Claude desktop app: preview config `dispatch-board`

How to play a session:
1. **Start session**: a company day passes. Customers pay what is due,
   the daily overhead ($10,000) is charged, new cargo and charter offers appear.
2. **Best options** ranks missions for every available aircraft: cargo legs,
   position + cargo, charters, and pure positioning (scored with what the
   aircraft could earn from there next session). Click one to see it on the
   map and its costs; **Accept mission** holds its cargo for you (off the
   market, price locked, no expiry). A mission has at most 3 legs.
2a. The accepted mission replaces the list. Fly its legs in order, now or
   in later sessions: **Leg N flown** settles that leg with estimated block
   hours and fuel. Legs flown in one session add up to at most 14 h; the
   board says when the next leg must wait for the next session.
   **End session** closes the day after flying some legs; the aircraft waits
   where it landed at no cost. The session closes by itself after the last
   leg. **Abandon mission** returns the unflown cargo to the market
   (delivered cargo is still paid, −0.5 reputation).
   Every aircraft's best four are listed (scroll for more). Cargo flights
   also show **empty**: what the same legs would cost flown without cargo,
   so a loss-making load can be compared with just ferrying the aircraft.
3. **Aircraft** lets you pick one aircraft and price your own legs; cargo is
   loaded automatically on legs scheduled for its type, other legs fly
   empty.
4. **Skip session** closes the day without flying (−0.5 reputation). With a
   mission open, the aircraft keeps waiting.

On the cloud board, SimBrief plans need the board's own Navigraph login:
**Sign in to Navigraph** appears there until it has one (infra/gcp/README.md, 4a).

**Plan leg N in SimBrief** appears once a mission is accepted. It plans the
next leg only, with the aircraft's SimBrief profile, NWC callsign and the
board's cargo in kg (0 passengers; ferry legs empty). Plan each leg shortly
before flying it: a plan must be under 24 hours old at release. This needs a
Navigraph login (locally `NAVIGRAPH_*` in `.env`, set up once with
`python scripts/_navigraph_device_auth.py`). If SimBrief can't make the plan,
the board links its pre-filled form, and you then let the board read the plan.
Weight rules (raw kg under KGS, `pax=0`, `manualpayload`) are documented in
`src/integrations/simbrief_client.py`.

On the map: coloured dots are parked aircraft (number of each type), grey
circles are airports sized by today's open cargo value, purple dashed lines
are charter offers, and the selected mission is drawn bold (dashed white =
positioning).

## Economy stress test

`economy_sim.py` plays the economy with simulated players across market
scenarios and writes `output/economy_sim.html`; see `docs/economy_design.md`.

`daily_options.py` checks the board's day-to-day view instead of the year:
it plays new companies and counts the profitable (green) options on each
day. Run both after changing `data/economy.json`.

```powershell
.venv\Scripts\python -I visualisation\daily_options.py --seeds 8 --days 30
```

## Start-position study

`placement_study.py` simulates company days of cargo and charter offers and
finds where each aircraft should start: with one aircraft flown per session,
an aircraft is worth what it adds to the best mission available that day, so
aircraft are spread over the airports where each type earns most. It also
prices one extra aircraft of each type.

```powershell
.venv\Scripts\python -I visualisation\placement_study.py --days 40 --seeds 6
```

Output: `output/placement_study.json` (git-ignored).
