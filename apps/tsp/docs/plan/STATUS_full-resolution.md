# Status

## Resume here
Current task: T2 - Raw parsing and thinning (in progress)
Next: T3, T4
Notes for whoever resumes: branch `develop/tsp/agent-full-resolution` (from `develop/main` cffbe9b).
Tests: `APP_SRC=app TEST_FILTER='^unit:' bash tests/run.sh webapp_grl_tsp:local` (Git Bash, Docker);
full: `APP_SRC=app bash tests/run.sh webapp_grl_tsp:local`. Baseline 2026-11-14: 56 unit tests pass; after T1: 93 total (79 unit).
No lint config in this repo. Raw fixtures are recorded from the local monitoring_db dev API (localhost:8099).

## Done
- T1 - Client.raw (shared _fetch/_chunk, datetime chunks, MDB_API_RAW_CHUNK_YEARS=1), fake /raw, raw fixtures (QAA 2021-08, KAN_OBO_B 1968), 23 tests - (this commit)

## Plan changes
