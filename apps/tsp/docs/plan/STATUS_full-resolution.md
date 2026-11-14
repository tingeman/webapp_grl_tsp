# Status

## Resume here
Current task: USER STEP - retest the zoom-toggle fix (24872f4) in the browser
  Start: in this repo, `docker compose -f compose.develop.yml up -d` (needs the monitoring_db dev stack
  on localhost:8099), open http://localhost:8052/app/tsp/.
  1. Load KAN2005-01 (Campbell logger) with Daily off; zoom into a few weeks.
  2. Daily on: the same window stays, as daily means.
  3. Daily off: the same window at full resolution, filling the plot (the bug: only a segment on the full-length axis).
  4. Double-click (full period), then toggle both ways: the full period each time.
  5. Repeat 1-3 on QAA2017-03. Stop: `docker compose -f compose.develop.yml down`.
  Result goes here; if OK the orchestrator merges into develop/main.
Next: after a passing retest: merge into develop/main (user's go-ahead given after the test), TSP roadmap (usage line per Load for web server plan T10); release/deploy by the user (new image tag; MDB_API_MAX_PARALLEL=2 in webapp_grl_tsp.env)
Notes for whoever resumes: branch `develop/tsp/agent-full-resolution` (from `develop/main` cffbe9b).
Tests: `APP_SRC=app TEST_FILTER='^unit:' bash tests/run.sh webapp_grl_tsp:local` (Git Bash, Docker);
full: `APP_SRC=app bash tests/run.sh webapp_grl_tsp:local`. Baseline 2026-11-14: 56 unit tests pass; after T1: 93 total; after T2: 120 total; after T3: 136 total; after T4: 137 total; after review fixes: 141 total; after gthread: 142 total; after zoom-toggle fix: 144 total.
Known limit: a zoom answer arriving after a later toggle is not guarded by a token; mitigated by disabling the switch while load/zoom run and by dcc.Loading over the graph.
No lint config in this repo. Raw fixtures are recorded from the local monitoring_db dev API (localhost:8099).
rawseries series dicts carry min/max as None lists so timeseries_figure keeps working; T3 may drop them.

## Done
- T1 - Client.raw (shared _fetch/_chunk, datetime chunks, MDB_API_RAW_CHUNK_YEARS=1), fake /raw, raw fixtures (QAA 2021-08, KAN_OBO_B 1968), 23 tests - 39a8f98
- T2 - app/rawseries.py parse_raw + thin (min/max per bin, Thinned.bin_seconds, None breaks), shared trumpet.ground_sensors, 27 tests - f71f219
- T3 - ts-daily switch, ts-resolution label, ts-view store (keys + window), load/toggle/zoom callbacks, raw figure mode, 16 tests - ed3a98a
- T4 - README Daily switch section, smoke check callback_raw (+ run.sh registration) - 008337b
- Review fixes - ts-view.resolution drives zoom, failed toggle resets switch, toggle no-op when already drawn, switch disabled during load/zoom, year band skips empty figure, 4 tests - 14b008f
- Extra (user request) - gunicorn 2 gthread workers x 4 threads, smoke concurrency check (fake API /__delay), process check asserts threads - f42b724
- Browser-test fix - toggle keeps the zoom: explicit xaxis.range from ts-view.window (both resolutions), window clipped to the period, 2 tests - (this commit)

## Plan changes
- 2026-11-14: user browser test OK (KAN2005-01 10 years, QAA2017-03: responsive, zoom thinning, double-click reset, pan, hover, full record raw, slider, switch disabled during load) except: toggle to daily while zoomed resets to the full series; toggling back to raw then shows only the stored window on the full-length axis. Fix: set xaxis.range explicitly from ts-view.window on toggle (both directions).
- 2026-11-14: added gunicorn gthread change (user request, outside the original plan). Open: monitoring_db gunicorn threads and TSP MDB_API_MAX_PARALLEL=2, waiting for the user's server config.
- 2026-11-14: T3 added store `ts-view` (trace keys + visible window) so zoom/toggle never send the figure back to the server.
