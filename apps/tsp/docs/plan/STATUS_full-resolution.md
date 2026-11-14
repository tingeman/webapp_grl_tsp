# Status

## Resume here
Current task: fresh-context review of the whole change (in progress)
Next: fix review findings; then hand over (release/deploy by the user)
Notes for whoever resumes: branch `develop/tsp/agent-full-resolution` (from `develop/main` cffbe9b).
Tests: `APP_SRC=app TEST_FILTER='^unit:' bash tests/run.sh webapp_grl_tsp:local` (Git Bash, Docker);
full: `APP_SRC=app bash tests/run.sh webapp_grl_tsp:local`. Baseline 2026-11-14: 56 unit tests pass; after T1: 93 total; after T2: 120 total; after T3: 136 total; after T4: 137 total.
No lint config in this repo. Raw fixtures are recorded from the local monitoring_db dev API (localhost:8099).
rawseries series dicts carry min/max as None lists so timeseries_figure keeps working; T3 may drop them.

## Done
- T1 - Client.raw (shared _fetch/_chunk, datetime chunks, MDB_API_RAW_CHUNK_YEARS=1), fake /raw, raw fixtures (QAA 2021-08, KAN_OBO_B 1968), 23 tests - 39a8f98
- T2 - app/rawseries.py parse_raw + thin (min/max per bin, Thinned.bin_seconds, None breaks), shared trumpet.ground_sensors, 27 tests - f71f219
- T3 - ts-daily switch, ts-resolution label, ts-view store (keys + window), load/toggle/zoom callbacks, raw figure mode, 16 tests - ed3a98a
- T4 - README Daily switch section, smoke check callback_raw (+ run.sh registration) - (this commit)

## Plan changes
- 2026-11-14: T3 added store `ts-view` (trace keys + visible window) so zoom/toggle never send the figure back to the server.
