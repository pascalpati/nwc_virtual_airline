# How realistic is NWC? A comparison with real cargo airlines

30 December 2026, for board version v17.

> **Update, same day:** items 1 (hold volume) and 2 (fuel, rates and hire) have since been built, with the values listed in [economy_design.md](economy_design.md), section 3.3. The out-of-date text in item 8 is corrected too. The rest of this report describes v17 as it was.

## Summary

NWC's basic shape is sound. Hiring aircraft with crew, paying your own fuel and fees, uneven trade lanes and cargo that follows airport size all match how real cargo airlines work. Four things do not:

1. **Aircraft can carry more than fits inside.** Every shipment has a volume and every aircraft has a hold volume, but the game never compares them. In simulation, 19–31% of loaded flights would not physically fit.
2. **Prices come from different years.** Cargo rates are from 2024. Fuel is priced about 40% above today's level. Hire is below the only 2026 rate table I found.
3. **The world's biggest freighter lanes are missing.** There is no route between Asia and Europe, and only one between Asia and North America.
4. **A UK airline could not legally fly most of the network itself.** Only about 6% of simulated flights touch the UK. This can be solved with an explanation instead of a rule.

**Recommended order:** fix hold volume first, then update fuel, rates and hire together, then add the Asia lanes. Adding the lanes before updating prices would make them loss-making round trips.

## How the comparison was made

- **NWC figures** come from the game's own code and data. Most are from 16 simulated companies playing 156 days each at normal difficulty, with the "casual" automatic player. A human will choose differently.
- **What-if results** use 12 simulated companies per case. Differences of a point or two of margin are within the noise.
- **Real figures** are linked. Broker and trade-press figures are weaker than company or IATA figures, and are marked where it matters.

## NWC next to a real cargo airline

Cargolux is the best-documented all-freighter airline, but it flies long-haul 747s, so it compares best with NWC's 777F and MD-11F.

| Measure | NWC | Cargolux 2025 | Verdict |
|---|---|---|---|
| Profit margin | 25.7% (27.3% for the best player) | 13.7% after tax | High, but NWC has no overheads or tax |
| Revenue per block hour | $36,100 (777F $41,400) | about $22,800 | High, because NWC's flights are short |
| Average flight | 2.7 block hours | about 6.9 block hours | Short for widebodies |
| Load factor | 79% by weight | 65.0% | High, partly because volume is ignored |
| Flying per day | 3.4 hours, one aircraft | 13.6 hours per aircraft | Fine for a one-pilot game |

Cargolux's revenue, profit, hours, flights and load factor are from [STAT Times](https://www.stattimes.com/air-cargo/cargolux-posts-465-million-profit-after-tax-in-its-55th-year-1358964); the per-hour, per-flight and margin figures are my arithmetic. For wider context:

- IATA expects an industry cargo load factor of 46.7% for 2026, including passenger aircraft holds ([Cargo Newswire](https://cargonewswire.com/iata-forecasts-slower-air-cargo-growth-in-2027-as-exceptional-market-drivers-ease/)).
- Atlas Air's hired-out aircraft averaged 8.6 hours a day in early 2019 ([Atlas Air](https://www.globenewswire.com/news-release/2019/05/01/1813475/0/en/atlas-air-worldwide-reports-first-quarter-results-updates-full-year-2019-outlook.html)).

### By aircraft

| | 777F | MD-11F | 737-800BCF |
|---|---|---|---|
| Average leg | 1,504 nm | 1,270 nm | 432 nm |
| Margin | 21.7% | 29.0% | 22.8% |
| Empty positioning, share of hours | 8.3% | 5.9% | 17.3% |
| Typical profit per mission | $42,500 | $38,700 | $4,200 |
| Loaded flights that would not fit | 19% | 31% | 20% |

The RJ100 flew only 22 of about 2,500 missions, too few to judge.

## What should change

### 1. Hold volume is ignored: fix

Real freighters usually run out of space before they run out of weight. Average air cargo weighs about 160 kg per cubic metre ([ICAO](https://www2023.icao.int/Meetings/STA10/Documents/Sta10_Wp005_en.pdf)), and flights nearly always fill up by volume first ([Air Cargo News](https://www.aircargonews.net/statistics/2020/01/clive-data-services-airline-cargo-load-factors-35-higher-than-reported/)).

NWC already stores both numbers: 653 m³ for the 777F, 530 m³ for the MD-11F and 185 m³ for the 737. It just never checks them. Light express and online-shopping parcels are therefore as easy to load as machine parts.

- **Change:** limit each leg by weight and volume, whichever fills first, and show both on the card. Shipment splitting would respect it too.
- **Effect:** the cargo that does not fit is 2.5–4.2% of revenue, depending on type. Loading choices become more interesting, because dense and light cargo mix well.
- **Effort:** medium. Loading, splitting, the job cards and the tests all need it.

### 2. Fuel, cargo rates and hire are from different years: update together

**Fuel is too expensive for today.** NWC's middle airport price is $1.38 per kg, about $175 a barrel. The world average was [$124.24 a barrel](https://cargofacts.com/future/fuel-sustainability/global-average-price-of-jet-fuel-drops-to-124-per-barrel/) in the week to 18 December, or about $0.98 per kg. NWC's level does fit 2026's crisis months better: IATA's June forecast for the year was [$152](https://www.iata.org/en/iata-repository/publications/economic-reports/global-outlook-for-air-transport-june-2026/), against about $90 in 2025.

**Cargo rates are too low for today**, except across the Atlantic:

| Lane | NWC, all-cargo average | Market, October 2026 |
|---|---|---|
| Asia to North America | $4.60–5.50 per kg | [$6.21–6.34](https://payloadasia.com/2026/11/xeneta-octoberr-ise-demand-maintains-air-cargos-steady-pace-growth/) |
| North-east Asia to Europe | $3.60–4.50 | [$4.97](https://www.bertling.com/news-pool/market/air-freight-market-update-november-2026/) |
| Europe to North America | $2.00–2.40 | [$2.31](https://payloadasia.com/2026/11/xeneta-octoberr-ise-demand-maintains-air-cargos-steady-pace-growth/) |

Average cargo yields worldwide were about [31% higher than a year earlier](https://phaata.com/en/logistics-market/iata-nhu-cau-hang-hoa-hang-khong-toan-cau-thang-102026-62516.html) in October.

**Hire looks cheap, but the evidence is weak.** One broker's 2026 table gives [$20,000–30,000 for a 777F and $5,000–9,000 for a 737-class freighter](https://www.acmiworld.com/10-best-cargo-aircraft-for-acmi-leasing-in-2026/), without naming a source. NWC charges $13,500 and $3,600. Another broker quotes only [$2,500–3,500](https://www.hagens.co.za/acmi-vs-dry-lease-africa.html) for 737 freighters in Africa. I found no MD-11F rate.

What each change would do to the profit margin:

| Case | Best player | Casual | Widebodies only |
|---|---|---|---|
| Now | 27.3% | 25.7% | 12.0% |
| Fuel at today's price | 31.4% | 30.3% | 18.0% |
| Rates +25% | 35.0% | 36.2% | 26.2% |
| Fuel and rates together | 41.1% | 39.0% | 31.8% |
| Hire +50% alone | 19.9% | 19.3% | −12.3% |
| **All three** | **31.8%** | **31.6%** | **18.0%** |

- **Change:** move all three together. Updating only fuel and rates makes the game too easy, and raising only hire kills widebody flying.
- **Starting point:** fuel about 30% lower, rates about 25% higher (less across the Atlantic) and hire about 50% higher. The hold limit from item 1 would take back a few more points. The final numbers need tuning, including how varied each type's flights stay.
- **Effort:** medium, mostly tuning.

### 3. The biggest freighter lanes are missing: add after item 2

Shanghai connects only to Tokyo, Hong Kong and Singapore. Hong Kong has no route to Europe or America. These lanes are the core business of real long-haul freighter airlines.

At today's NWC prices they would lose money. For a 777F at 80% load and average rates:

| Flight | Out | Back | Round trip |
|---|---|---|---|
| Shanghai–Leipzig | +$60,000 | −$157,000 | −$97,000 |
| Shanghai–Los Angeles | +$71,000 | −$186,000 | −$115,000 |

That imbalance is realistic. With today's fuel and 25% higher rates, but hire unchanged, Shanghai–Leipzig becomes about +$60,000 for the round trip. When I added seven Asia lanes at current prices, the casual player's margin fell from 25.7% to 17.2%.

- **Change:** add about six lanes, such as Shanghai and Hong Kong to Leipzig, East Midlands and Los Angeles. Check that hire at the new level still leaves a viable round trip.
- **Later:** several major cargo airports are missing altogether, including Memphis, Anchorage, Louisville, Seoul Incheon, Miami, Doha, Taipei, Frankfurt, Luxembourg and Liège.
- **Tokyo:** NWC uses Haneda. Narita handles far more international cargo: [2.04 million tonnes](https://www.customs.go.jp/tokyo/narita_haneda-cargo/narita_kamotsuryo2025.pdf) against [0.74 million](https://www.customs.go.jp/tokyo/narita_haneda-cargo/haneda_kamotsuryo2025.pdf) in 2025.
- **Effort:** small for lanes between existing airports, larger for new airports.

### 4. Traffic rights: explain, don't restrict

Where the casual player's flights go:

| Flight | Share | Could a UK airline fly it? |
|---|---|---|
| Between two other countries | 57% | Only with special rights |
| Inside the USA | 18% | [No, except in emergencies](https://edit.doi.gov/sites/doi.gov/files/uploads/20-AviationCabotageDOT.pdf) |
| Inside New Zealand, Australia, Turkey or an EU country | about 15% | Not checked country by country; usually reserved for local airlines |
| Between two EU countries | 4% | Only as part of a UK service, under bilateral deals |
| To, from or inside the UK | 6% | Yes |

The UK has cargo deals of this kind with [24 EU countries](https://assets.publishing.service.gov.uk/media/6a969bd63b22fb169dc18fd8/specialised-committee-on-air-transport-meeting-minutes-10-june-2026.pdf).

Enforcing this would remove most of the game. There is a believable explanation that fits NWC already: **NWC sells the cargo space, and a local partner airline with the right licence operates the hired aircraft.** A US partner can fly Chicago–Dallas legally.

- **Change:** say this in the company description and name a partner type on the job card, for example "operated by a US partner".
- **Effort:** small. No effect on money.

### 5. Air-traffic charges on ocean flights: small correction

NWC applies Europe's charging formula to the whole distance if either end is in Europe. East Midlands–New York is charged $11,900 for a 777F, although most of the flight is outside European airspace. The code says this is a deliberate shortcut.

- **Change:** charge the European rate only for the European part, and a lower rate for the rest.
- **Effect:** thousands of dollars on one long flight, but no clear change in overall margin when I roughly halved it.
- **Effort:** small.

### 6. Crew duty limit: optional

NWC allows 14 block hours. The UK limit for two pilots counts from reporting for duty, so it includes preparation and turnarounds: [13 hours for one or two flights and 12½ for three](https://www.legislation.gov.uk/eur/2014/83/annex/II/2020-12-31/data.xht?view=snippet&wrap=true) with a morning start. Night starts are shorter, about 11 hours, though I could only confirm that from a [secondary source](https://understandingeasa2016ftl.wordpress.com/easa-ftl/oro-ftl/oro-ftl-205-flight-duty-period-fdp/).

Allowing an hour for reporting and one or two for each turnaround, none of the casual player's missions broke the daytime limit and 3.8% broke the night one. Real airlines add a third or fourth pilot for longer flights, so very long legs are still realistic.

- **Change:** none needed. If you want it, show "needs a relief crew" above 13 duty hours.

### 7. MD-11 numbers: your choice

NWC's pool has ten MD-11Fs. The real type was grounded after the UPS crash in November 2025. UPS [retired its fleet](https://www.aerotime.aero/articles/fedex-md11-return-may-ups-retirement). FedEx resumed flights in May 2026 and planned to bring back [25 more](https://finance.yahoo.com/markets/stocks/articles/fedex-return-full-md-11-111835815.html), and Western Global had [two flying in June](https://en.wikipedia.org/wiki/Western_Global_Airlines). I found no count for December.

Ten for hire is therefore generous, and the MD-11F is also NWC's most profitable type. A smaller pool would be more realistic but would reduce variety, so I would leave it unless you want the realism.

### 8. Out-of-date text: tidy up

[economy_design.md](economy_design.md) still says jobs pay after 14 company days (line 67; it is now 3) and that NWC sees 12% of the market (line 177; it is now 15% at normal difficulty).

## What is already realistic

- **Hiring with crew, maintenance and insurance included**, while NWC pays fuel, landing, handling and navigation. This is the [standard split](https://www.acmiworld.com/10-best-cargo-aircraft-for-acmi-leasing-in-2026/), and minimum hours are normal too.
- **Unbalanced lanes.** Flights out of Asia pay several times the return.
- **737 cargo limit of 20.1 tonnes.** Boeing gives 23.95 tonnes by structure and [20.8 tonnes when limited by volume](https://www.boeing.com/resources/boeingdotcom/commercial/services/assets/brochure/737_800BCF.pdf).
- **Cargo by airport size.** Hong Kong's 5.0 million tonnes matches the [latest 5.1 million](https://aci.aero/2026/07/15/worlds-busiest-airports-atlanta-holds-asia-climbs-strong-demand-while-asia-pacific-growth-reshape-the-rankings/). Shanghai (3.8 against 4.1) and East Midlands (375,000 against [413,664](https://aircargoweek.com/east-midlands-airport-powers-6-2bn-uk-economy-with-record-cargo-growth/)) are slightly old.
- **East Midlands as home base.** It hosts the main UK hubs of DHL, UPS and FedEx.

## Simplifications worth keeping

These differ from real life, but they are your decisions or they make a one-pilot game work:

- **An idle day costs nothing.** Real airlines pay for parked aircraft. NWC owns none, so this holds together.
- **Customers pay after 3 days.** Terms are [negotiated case by case](https://www.iata.org/globalassets/cnsc/cns-2026/cns-flexipay-module-airline-fact-sheet-20260529.pdf); I found no standard period.
- **At most 3 legs, one aircraft per day, and time acceleration without penalty.**
- **No office costs or tax.** This is a large part of why margins beat Cargolux's.
- **Any type can be hired at short notice.** Real contracts usually commit you to monthly hours.

## Not checked

I found no reliable public figures for landing and handling prices by airport, typical 737 freighter hours per day, how many RJ100-type freighters still fly, or commission rates. NWC's values for these are neither confirmed nor contradicted here.

## Suggested plan

| Step | Change | Realism gain | Effort | Effect on profit |
|---|---|---|---|---|
| 1 | Hold volume limit | High | Medium | Slightly lower |
| 2 | Fuel, rates and hire from the same date | High | Medium | Tuned to stay close to now |
| 3 | Asia–Europe and Asia–America lanes | High | Small | Depends on step 2 |
| 4 | Local partner airlines in the story | Medium | Small | None |
| 5 | Ocean air-traffic charges, old text | Low | Small | About none |
| Optional | Relief crew label, fewer MD-11Fs, Narita, new hubs | Medium | Varies | Varies |
