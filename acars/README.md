# NWC ACARS recorder

Runs on the PC with MSFS 2024, records each released flight and reports it to
the dispatch board. It only reads from the simulator. Design:
[docs/acars_design.md](../docs/acars_design.md).

## Set up once

1. Node.js 20.17 or later.
2. Copy `config.example.json` to `config.json` and put the board's address in it.
   A cloud board also needs `gcloud auth login` once on this PC.

## Each flight

1. Start `start.cmd` and leave its window open, before or after MSFS.
2. On the board: *Plan leg in SimBrief*, then *Release flight*.
3. Fly. Set the parking brake and shut the engines down at the end.
4. On the board: check the flight report and press *File report and settle*.

If the internet or the board goes away, the recorder keeps the flight in
`data/flights/` and sends it later. If MSFS crashes, start it again close to
where you were, or fly the leg again.

A flight without a release doesn't count for the company. The recorder warns
you in its window and still saves it as `data/flights/UNASSIGNED-…` (the ten
newest are kept).

## Tests

`npm test` here, and `.venv\Scripts\python -m unittest tests.test_acars` in the
project folder. Neither needs MSFS.

For a local board: `node recorder.js --board http://127.0.0.1:8766`
