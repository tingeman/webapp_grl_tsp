# Status

## Resume here
Current task: none - plan complete, reviewed, findings fixed
Next: user tries it in the dev stack; release/deploy by the user (new image tag; optional MDB_API_RAW_CHUNK_YEARS in dtu_sus_web_server)
Notes for whoever resumes: branch `develop/tsp/agent-full-resolution` (from `develop/main` cffbe9b).
Tests: `APP_SRC=app TEST_FILTER='^unit:' bash tests/run.sh webapp_grl_tsp:local` (Git Bash, Docker);
full: `APP_SRC=app bash tests/run.sh webapp_grl_tsp:local`. Baseline 2026-11-14: 56 unit tests pass; after T1: 93 total; after T2: 120 total; after T3: 136 total; after T4: 137 total; after review fixes: 141 total; after gthread: 142 total.
Known limit: a zoom answer arriving after a later toggle is not guarded by a token; mitigated by disabling the switch while load/zoom run and by dcc.Loading over the graph.
No lint config in this repo. Raw fixtures are recorded from the local monitoring_db dev API (localhost:8099).
rawseries series dicts carry min/max as None lists so timeseries_figure keeps working; T3 may drop them.

## Done
- T1 - Client.raw (shared _fetch/_chunk, datetime chunks, MDB_API_RAW_CHUNK_YEARS=1), fake /raw, raw fixtures (QAA 2021-08, KAN_OBO_B 1968), 23 tests - 39a8f98
- T2 - app/rawseries.py parse_raw + thin (min/max per bin, Thinned.bin_seconds, None breaks), shared trumpet.ground_sensors, 27 tests - f71f219
- T3 - ts-daily switch, ts-resolution label, ts-view store (keys + window), load/toggle/zoom callbacks, raw figure mode, 16 tests - ed3a98a
- T4 - README Daily switch section, smoke check callback_raw (+ run.sh registration) - 008337b
- Review fixes - ts-view.resolution drives zoom, failed toggle resets switch, toggle no-op when already drawn, switch disabled during load/zoom, year band skips empty figure, 4 tests - 14b008f
- Extra (user request) - gunicorn 2 gthread workers x 4 threads, smoke concurrency check (fake API /__delay), process check asserts threads - (this commit)

## Plan changes
- 2026-11-14: added gunicorn gthread change (user request, outside the original plan). Open: monitoring_db gunicorn threads and TSP MDB_API_MAX_PARALLEL=2, waiting for the user's server config.
- 2026-11-14: T3 added store `ts-view` (trace keys + visible window) so zoom/toggle never send the figure back to the server.
