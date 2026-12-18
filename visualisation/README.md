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
