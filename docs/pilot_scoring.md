# Pilot score: comparison and measuring plan

Status: **trial since 2026-12-24.** Flights are scored (`src/acars/score.py`) and shown in
the Pilot score tab; reputation and money don't change yet. The rules themselves are
in `data/pilot_rules.json` and shown on the board at `/rules`. That file is the
only place where rules, limits and points are kept; the scorer reads it too. A limit is a
number in `n`, and the texts on the page are filled in from it.

## 1. How others score (read 2026-12-24)

| | NWC (proposed) | Newsky | JetStream Virtual | VASystem | vDLH (on vAMSYS) |
|---|---|---|---|---|---|
| Score | 0–100, points earned per rule | 0–10, with penalties | Starts at 100, points deducted | 0–100 %, points earned per phase; under 70 % is refused | Penalty points |
| Landing | g-force, best 1.05–1.40 | g-force, best 1.05–1.40 (1.50 in strong wind) | ft/min: −5 beyond 600, −10 beyond 900 | ft/min; softer earns a bonus | Landing rate is a scoring factor |
| Stable approach | From 1,000 ft, half points from 500 ft; up to 1,000 ft/min, 10 kt, 10° | Below 200–400 ft by size: up to 1,500 ft/min, 20° | Checked at 1,000 ft, reported, no points | Gear, flaps, speed and pitch at 1,000 ft | Stable at 1,000 ft or go around |
| Landing configuration | By 1,000 ft | By 500 ft (airline can set it) | Gear: −5 under 1,000 ft, −10 under 400 ft | Below 1,000 ft | Part of the stable approach |
| Landing lights | Off by 12,000 ft, on by 9,000 ft | Only that they are off above 10,000 ft | −2 off below 9,000 ft, −1 on above 12,000 ft | Off in cruise, on for the approach | not listed |
| 250 kt below 10,000 ft | 250 + 5 kt, more when heavy | not listed | 260 kt | 250 kt | not listed |
| Taxi speed | 30 kt | not listed (runway exit 50 / 20 kt) | 35 kt | 30 kt | 30 kt |
| Seat belt sign | 2 points, once proven per aircraft | not listed | Logged only | not listed | not listed |
| Time acceleration | Allowed above 3,000 ft | Airline choice: banned, or less revenue | not listed | not listed | Banned |
| Departure on time | Not scored: company time | ±15 min | not listed | 10 min preparation | Simulator time matches the booking |
| Fuel | 30 min and 90 % of planned reserve; up to 5 % over plan, less is fine | 25 min and 90 % of planned reserve | not listed | not listed | Company minimum, checked against the plan |
| Go-around | Clears the abandoned approach | Same | Counted | not listed | Required when unstable |

Sources: [Newsky](https://wiki.newsky.app/en/flight/rating-system),
[JetStream Virtual](https://jetstreamvirtual.com/library/logger-rules),
[VASystem](https://vasystem.org/support/flight-scoring),
[vDLH](https://vamsys.io/vdlh/rules). Stable-approach limits:
[SKYbrary](https://skybrary.aero/articles/stabilised-approach) (1,000 ft in cloud,
500 ft in clear weather, 1,000 ft/min). "Not listed" = not on the page read.

**Changes from economy_design.md 3.5:** 0–100 instead of 0–10 (reputation effect
unchanged: (score − 70) / 20), a stricter approach, landing lights also checked on
below 10,000 ft, and company rules worth 20 points.

## 2. What real airlines watch

Lights and seat belts are a small part. Airlines run flight data monitoring:
every flight is compared with a list of events. The EASA example list covers
rejected take-off, take-off pitch, lift-off speed, height loss after take-off,
slow climb-out, climb-out speed, high descent rate, go-around, low approach,
glide slope, approach power and speed, landing flap and pitch, bank, g-force,
wrong configuration, ground and collision warnings, stall margin and aircraft
limits ([EASA indicators](https://www.easa.europa.eu/sites/default/files/dfu/EAFDM__standardised_FDM-based_indicators_v2_Ed2017.pdf),
table 1). Fuel is the other half of company procedure: smooth descents, late
gear and flaps, reduced thrust, idle reverse, one-engine taxi, little APU use
([OpenAirlines](https://blog.openairlines.com/22-fuel-efficiency-procedures-for-flight-ops)).
EASA gives events, not limits: each airline sets its own. **The limits in the
rules file are NWC starting values.**

**Experimental checks** collect data without points (16 left, 10 of them from
today's recordings; four moved into the score on 2026-12-30, see below). Measured on the two real flights:

| Check | Starting limit | VHHH-WSSS 777F | ENGM-EKCH 737 |
|---|---|---|---|
| Rotation | 2-3 deg/s | 2.4 | 2.3 |
| Nose angle at lift-off / touchdown | learn per type | 6.7 / 4.0 deg | 7.6 / 2.0 deg |
| Height loss after take-off | 100 ft | 0 | 0 |
| Descent rate near the ground | 2,000 below 2,500 ft, 1,500 below 1,500 ft | **2,534 at 2,360 ft, over 2,000 for 8 s** | **1,746 at 540 ft, over 1,500 for 14 s** |
| 50 ft to touchdown | 4-8 s | 6.0 s | 6.2 s |
| Wind at landing | tailwind 10 kt | 4 kt head, 3 cross | 12 kt head, 7 cross |
| Braking, 3 s average | 0.34 g (777F), 0.43 g (737) | **0.55 g, from 63 to 32 kt** | 0.20 g |
| Fastest tight turn, taxi out / in | 15 kt | 15 / **21** | 13 / 13 |
| Level flight in the descent | 150 s | 26 s | 67 s |
| Landing flaps set | 3,000-1,500 ft | 1,775 ft | 2,072 ft |
| First flap retraction | 1,000-3,000 ft | 2,910 ft | 2,358 ft |

The flap lever passes through other positions while it moves, so a setting only
counts once it has stayed for 3 seconds.

**Scores of the two real flights:** Singapore 92 (73 of 79 points measured; lost 3 for
speed and 3 for descent rate), Copenhagen 81 (63.5 of 78; descent rate 1,746 ft/min
at 540 ft, so the approach was unstable and its points were halved).

**Braking limits** are the strongest autobrake setting of each type, so using
autobrake is never a fault: 737 0.43 g, 777F 0.34 g, MD-11F 0.28 g (MED), RJ100
0.30 g (own value, no source found). Both real landings slowed at a steady
0.155 g, which is autobrake 2; the peak at Singapore came after that, probably from
the pedals. Figures are from forums: [737](https://www.pprune.org/tech-log/615757-737-autobrake.html),
[777](https://forum.pmdg.com/forum/main-forum/pmdg-777-forum/117982-pmdg777-autobrake-is-a-bit-weak-after-the-update%EF%BC%9F),
[MD-11](https://www.airliners.net/forum/viewtopic.php?t=1475865). An
[incident report](https://avherald.com/h?article=4d8300ac) says the MD-11 rates
were raised in the early 2000s.

**Version 0.5 (2026-12-30), after seven recorded flights:**

- Using less fuel or time than planned gives full points. Only going over costs
  points. Landing with too little fuel is still caught by the reserve rule.
- Four checks that worked on all seven flights (737, 777F, RJ100; the MD-11 hasn't
  flown yet) now count. The total stays 100:

| Now scored | Points | Taken from | Outside the limit so far |
|---|---|---|---|
| Braking | 2 | Look after the engines, 3 to 1 | 1 of 7 (0.55 g, Singapore) |
| Taxi speed in tight turns | 1 | Taxi speed, 3 to 2 | 2 of 7 (16 and 21 kt) |
| Smooth descent | 1 | Time, 2 to 1 | 0 of 7 |
| No height loss after take-off | 1 | Landing lights, 2 to 1 | 0 of 7 |

- Not yet: rotation (3.7 and 3.8°/s on two good take-offs), 50 ft to touchdown (3 of
  7 over 8 s, all soft landings) and early gear and flaps (1,223 ft on the RJ100 is
  fine under the approach rule) need better limits. Descent rate near the ground
  would punish the same mistake as the approach rule. Flaps up has one flight at
  5,603 ft. Tail clearance and flap speeds need limits per type.
- Wind, rejected take-offs and one-engine taxi stay as notes: they are not faults.

**Weak spot:** no manufacturer text was found for the 3-minute engine rule. A
forum quote of the 737 manual says at least 2 minutes before take-off. 3 minutes
stays as NWC's own rule until something better turns up.

## 3. Measuring more

80 of 100 points can be scored from recordings made today. New readings, all
listed in the MSFS 2024 documentation. Whether each add-on aircraft fills them
in has to be tried on each type.

| Step | Readings | Gives |
|---|---|---|
| **A. Switches and weather** (small change to `acars/sim.js`) | CABIN SEATBELTS ALERT SWITCH, LIGHT TAXI, SEA LEVEL PRESSURE, KOHLSMAN SETTING STD, AMBIENT TEMPERATURE / PRECIP STATE / IN CLOUD, ON ANY RUNWAY, SURFACE CONDITION, TRANSPONDER CODE | Seat belts (2 points), local pressure (2), strong wind and wet runway allowances, emergency 7700, taxi light and icing notes |
| **B. Runways** | The simulator's own runway positions for the departure and arrival airport (SimConnect facility data; the library supports it) | Take-off and landing centreline (5), touchdown zone (5), runway exit (2), lined up on the approach (4) |
| **C. Handling details** | TURB ENG N1, GENERAL ENG THROTTLE LEVER POSITION, TURB ENG REVERSE NOZZLE PERCENT, SPOILERS ARMED / HANDLE POSITION, ENG ANTI ICE, STRUCTURAL ICE PCT, autopilot and autothrottle state | Notes in the report: reverse thrust, spoilers, anti-ice, flown by hand or autopilot |

A and B together bring the total to 100 points.

**Public runway data is not good enough.** Tried with OurAirports on both real
flights: it covers all 60 airports and fits at EKCH 22L, but at WSSS 02L it puts
the aircraft a steady 51 m off the centreline through the whole landing roll, on
a 60 m wide runway. Its position doesn't match the simulator's.

**The speed target** is the pilot's own average between 500 ft and touchdown.
The approach speed the crew set in the aircraft isn't a standard reading.

**Proving a reading:** record it for every flight, note per aircraft type whether
it was ever seen to change, and score it only then (`data/acars_profiles.json`).

**Cost:** the switches come only when they change, so the load on the PC (0.11 %
of one core on the first 777F flight) should hardly move. Measure it again.

## 4. Order of work

1. Agree the rules (version 0.3 → 1.0).
2. Done: scorer in `src/acars/score.py`, reading `pilot_rules.json`; **Pilot score** tab
   in the flight summary; both stored flights scored as tests. The tab lists the
   experimental values separately, without points.
3. Step A, then a test flight or gate check in each of the four types.
4. Step B, checked on the WSSS and EKCH landings flown again.
5. After 5 flights on a type, the score can start to change reputation. This, the
   crash charge and the inspection aren't built. Re-run `economy_sim.py` with a
   typical score first. From then on a filed score must no longer be worked out again
   when the rules change, as it is during the trial.
6. Step C, notes only.
