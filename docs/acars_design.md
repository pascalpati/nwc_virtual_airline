# NWC ACARS — design

Status: **approved 2026-12-22; phase 1 built, first real flights still to come.**
How to run the recorder: [acars/README.md](../acars/README.md).

ACARS watches each flight in MSFS 2024, reports it to the dispatch board and
lets the company settle on what actually happened. It covers Tasks 13.4, 13.5
and 14. The scoring table stays in [economy_design.md](economy_design.md) 3.5.

## 1. Principles

1. **Nothing to press in the cockpit.** The recorder waits in the background,
   finds the simulator and detects each phase by itself.
2. **Never lose a flight.** Everything is on disk within seconds. Closing the
   board or the browser, or a simulator crash, doesn't lose what was recorded.
3. **Money moves only when you file the report.** ACARS prepares it; you check
   it and press the button.
4. **Record facts, judge later.** The recorder only stores data. Times, scores
   and money are worked out from the recording, so a flight can be re-scored
   when a rule changes.
5. **Not measured means not penalised.** Add-on aircraft don't report every
   system reliably. A check that can't be trusted on a type shows "not
   assessed".
6. **No SimBrief plan, no flight.** Every leg needs its own valid plan, empty
   positioning legs included.
7. **Read only.** ACARS never controls the simulator. It sends flight data only to
   NWC's own board.

## 2. How a real cargo airline does it, and NWC's version

| Real airline | NWC |
|---|---|
| Operational flight plan | **SimBrief plan**, mandatory for every leg |
| Dispatch release: dispatcher and captain agree aircraft, route, payload, fuel | **Release flight** on the board, only with a valid plan |
| Load sheet | Expected zero-fuel weight, compared with the simulator |
| OOOI times (Out, Off, On, In) and fuel sent automatically | Same four events, detected from the simulator |
| Operations centre follows the flight | Live strip and map on the board |
| Captain's flight report | **Flight report**, pre-filled, filed by you |
| Flight data monitoring | Score 0–10 with the reason for every deduction |
| Lessor and fuel invoices | Hire on actual block hours, fuel on actual burn |

## 3. Parts

The company is played on the **cloud board** (decided 2026-12-22). A local
program collects the data and pushes it to the cloud through an API.

```
YOUR PC                                            GOOGLE CLOUD
MSFS 2024 --SimConnect--> Recorder --HTTPS API--> Dispatch board --> browser
                             |                    plan, phases, score, money
                             v
                     data/flights/<id>/
                     (safety copy on disk)
```

- **Recorder:** a small program on the PC with MSFS, using `node-simconnect`,
  which needs no SDK. You start it like simrate-control. It saves first, then
  sends, so an internet failure loses nothing.
- **Flight files:** `data/flights/<id>/` (git-ignored) holds the recording until
  the cloud has confirmed it, and stays as a backup.
- **Dispatch board:** all rules live here, in Python. The same code runs
  locally for tests and replays.
- **Aircraft profiles:** `data/acars_profiles.json`, one per type (737, 777F,
  MD-11F, RJ100): how to recognise it, which variables work, which checks apply.

### The API

The PC always makes the call; the cloud never connects to the PC.

| Request | When | Contents |
|---|---|---|
| `GET /api/acars/flight` | At start, then every minute until a flight is released | Which leg is released: aircraft, airports, plan |
| `POST /api/acars/live` | Every 15 seconds, and at once when the parking brake, wheels or engines change | Position, altitude, speed, fuel, simulation rate and those switches. The board works out Out, Off, On and In, and answers whether it wants the recording |
| `POST /api/acars/recording` | After In | The compressed recording, for the exact times and the score |

- **Sign-in:** the board stays private. The recorder uses the Google sign-in
  `gcloud` already has on the PC to get short-lived passes. No new password or
  key file.
- **No duplicates:** each message has the flight's ID and a number, so sending
  it twice changes nothing.
- **Offline:** unsent messages wait on disk and go in order when the internet
  is back.
- **Money:** the API can't move any. Only *File report* on the board does.
- **Free tier:** live positions stay in the board's memory; only phase changes and
  the final recording are written to the bucket, because its free monthly write
  allowance is small. If the board restarts, the next message refills it.
- **Browser:** the page asks the board for the latest state every few seconds
  while a flight is live, and rarely otherwise.

### Connection to the simulator: based on simrate-control

The recorder reuses the approach of `simrate-control` (reviewed 2026-12-22, the
GitHub version and the newer local copy): one `node-simconnect` connection over
a local Windows pipe, one subscription, and the simulator pushes the data. There
is no polling loop; the only timer retries the connection every 5 seconds.

Kept as it is: the library, the pushed data, the 5-second retry, the ground
contact timer that merges bounces into one landing, and the cap on time gaps.

Changed for ACARS:

| simrate-control | ACARS |
|---|---|
| Asks for 3-4 values on every simulated frame, all the time. A comment says "only when changed", but that option isn't switched on | Three subscriptions: slow values once a second; switches and lights only when they change; landing values every frame, only below 1,000 ft and on the runway |
| "Quit" and "connection closed" each start a retry, so one simulator exit can leave two connections | One retry at a time; old connections are closed first |
| Values from before a disconnect stay in memory | Cleared, and the gap is written to the recording |
| Time gaps and the landing timer use the PC clock, so 4 s on the ground at 4x is 16 s in the simulator | Simulator time, with pauses recorded |
| Electron: window, tray and overlay in several processes | One Node process without a window |
| Nothing is stored | Data is written to disk in small batches, outside the simulator |
| Can change the simulation rate | Sends no commands to the simulator |

simrate-control isn't changed, and both can run together: each is a separate
SimConnect client.

## 4. Life of a leg

| State | What happens |
|---|---|
| **Planned** | Mission accepted, as today |
| **Plan ready** | The board made the SimBrief plan for this leg and has read it back |
| **Released** | You press *Release flight*. Plan, session, credit and 14-hour checks run now; the SimBrief figures are fixed. ACARS waits for this flight |
| **Out** | Parking brake released and the aircraft first moves |
| **Off** | Main wheels leave the runway |
| **On** | Main wheels touch down for good (bounces count as one landing) |
| **In** | Stopped, parking brake set, engines off |
| **Report ready** | You check and file it |
| **Closed** | Leg settled; the aircraft is at the destination |

- **Block time** is Out to In in elapsed simulator time. At 4x, one real hour
  counts as four. Pauses don't count, and changing the simulator's time of day
  has no effect.
- **Fuel** is fuel at Out minus fuel at In. A jump in the tanks is flagged.
- A released flight can be cancelled before Off at no cost.
- The session can't be ended or skipped while a flight is released.
- An overrun past 14 hours or the credit limit still settles: the flight has
  already happened.

### The SimBrief plan (mandatory)

*Release flight* stays disabled until the board has read the plan back from
SimBrief and all of this is true:

- it is for this aircraft profile, departure and destination;
- it was made in the last 24 hours (real time);
- its cargo matches the leg. If SimBrief can carry less, the board shows the
  difference and you either leave that cargo behind, unpaid, or don't go.

The plan then gives the planned block time, fuel, payload and zero-fuel weight
for the departure checks and the flight report. A changed or new plan needs a
new release.

There is no way round it: without a Navigraph login, or while SimBrief is down,
no leg can be released. The pre-filled SimBrief form still works for making the
plan, but the board must be able to read it back. Filing by hand also needs the
plan.

For the build: the plan's ID is the same each time an aircraft flies the same
route, and today's `fetch_ofp` falls back to your latest plan when it finds
none. Release must check the plan's time and contents, and never use that
fallback.

### Checks before departure (warnings, not blocks)

- Aircraft type matches. The first time you use a new variant, you confirm it.
- Position is at the planned departure airport.
- Zero-fuel weight matches the load sheet, within a tolerance set per type.
- Fuel is at least the planned fuel.

If the type or departure airport is still wrong at take-off, the recording
isn't linked to the leg automatically. You decide on the report.

## 5. When things go wrong

| Event | Proposed rule |
|---|---|
| Simulator crash or connection lost | Recording is kept. If the flight resumes near the same position (50 nm), altitude (5,000 ft) and fuel (10%), it continues and the gap is flagged; places MSFS shows while loading are ignored. Loaded at the departure airport instead, it starts again. Otherwise choose: fly it again at no cost, or settle on planned figures without a score. "Fly it again" is possible until the aircraft has landed somewhere other than the departure airport; in the air it asks first |
| ACARS missed the flight | Fill in the same report by hand, pre-filled from the SimBrief plan. No score |
| Wrong figure recorded | Correct it with a reason. The recorded value is kept beside it |
| Diversion | Actual hire and fuel, revenue −25%, and NWC recovers the aircraft and cargo to the planned destination for a fixed fee (2 block hours of hire). The leg then counts as flown |
| Cargo not loaded, or part loaded | You are paid for the share actually carried |
| Emergency (7700) | No score, normal costs |
| Heavy landing over 2.2 g | 2-day inspection and a damage charge (phase 2) |
| Crash | The report asks you to confirm that it was a crash, not a simulator fault. Then the charge in economy_design.md 3.5 applies (phase 2) |
| Slew or teleport in flight | Flagged; no score; settle on planned figures |

Two of these change economy_design.md 3.5: a payload mismatch there voids all
the revenue, and the diversion amounts there are not yet set.

## 6. On the dispatch board

1. **Status light in the header:** Simulator off / Connected / Recording /
   Connection lost.
2. **Mission panel:** each leg shows *Plan in SimBrief*, then *Release flight*,
   which replaces *Leg flown*. *File by hand* is
   the fallback. After release it shows the departure checks.
3. **Live strip** while flying: phase, OOOI times, altitude, speed, fuel,
   distance to go and expected arrival.
4. **Flight report** after In: planned against actual for block time, fuel,
   payload and profit; the landing; events; the score with its deductions;
   *File report*.
5. **Flights tab:** every filed flight. Clicking one opens its **flight summary**
   (built 2026-12-24), which also opens by itself after filing: result, flown
   route, height and time acceleration, touchdown, money, company. The drawings
   are worked out from the stored recording when first opened and kept in the
   flight's report.json. A flight's profit includes the minimum-hire charge,
   booked with the mission's last leg. Still to come: score and averages.
6. **Map (phase 3):** the aircraft, the track flown and the route ahead.
7. **Company messages (phase 3):** short automatic messages, as on a real ACARS
   printer: load sheet, OOOI confirmations, revised arrival time.

## 7. Money and reputation

- Hire = actual block hours × rate, with the mission minimum as today.
- Fuel = actual burn × that day's price. Fees and insurance don't change.
- Revenue = locked price × share of cargo carried, less any diversion cut.
- Reputation from flying: (score − 7) / 2 per revenue leg, as already designed.
- **Trial period:** the score is shown but has no effect for the first 5
  scored flights of each aircraft type, so wrong readings are found first.

## 8. Phases

| Phase | Delivers | Done when |
|---|---|---|
| **1. Record and settle** | The recorder, the API and cloud sign-in, mandatory SimBrief plan, release, OOOI, status light, live strip, flight report, filing by hand, resume after a crash | A real leg settles on its own times and fuel, and a flight survives losing the internet. Your first flights in each of the four types show which values can be trusted, including fuel under time acceleration |
| **2. Score** | Checks from economy_design.md 3.5, trial period, then reputation, inspections and crash rules | Recorded flights give the same score every time, and you agree with it on several real landings |
| **3. Live operations** | Map, flight detail page, company messages | You can follow a flight on the board's map |

Tests in every phase: replaying recorded and made-up flights, including bounces,
go-arounds, a rejected take-off, a diversion, a lost connection and 4x speed.
Every real flight you record becomes a new test.

## 9. Risks

- **Add-on aircraft** may not report lights, altimeter or payload through the
  standard variables. Until a type is marked as checked in the profiles, its
  payload reading is shown but doesn't change your pay.
- **Fuel under time acceleration** may not burn correctly in some add-ons.
  If so, that type settles on planned fuel at high rates.
- **Touchdown force** differs between tools. NWC's reading is compared with
  Newsky's for the same flights before it affects reputation.
- **SimBrief or Navigraph being down** stops new flights. That is the rule's
  price; a flight already released isn't affected.
- **Simulator updates** can break the connection. Filing by hand always works.

## 10. Left out on purpose

Pilot-to-controller messages, VATSIM, multiplayer, several pilots, and an
in-simulator panel. No phone access or control (decided 2026-12-22). An overlay can come after phase 3 if you miss it.
