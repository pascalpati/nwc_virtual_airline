# NWC ACARS recorder

Runs on the PC with MSFS 2024, records each released flight and reports it to
the dispatch board. It only reads from the simulator. Design:
[docs/acars_design.md](../docs/acars_design.md).

## Set up once

1. Node.js 20.17 or later.
2. Copy `config.example.json` to `config.json` and put the board's address in it.
   A cloud board also needs `gcloud auth login` once on this PC.

## Each flight

1. Double-click `start.cmd` (or a desktop shortcut to it), before or after
   MSFS. It opens the board at http://127.0.0.1:8767 in the browser and runs the
   recorder. Leave its window open; closing it stops both.
2. On the board: *Plan leg in SimBrief*, then *Release flight*.
3. Fly. Set the parking brake and shut the engines down at the end.
4. On the board: check the flight report and press *File report and settle*.

The starter restarts the recorder if it stops, and the board's page comes back
by itself after an internet or sign-in problem. Starting it twice only opens the
board again. If it says there is no Google sign-in, run `gcloud auth login`.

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
