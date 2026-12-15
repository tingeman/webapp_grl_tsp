# Status: one settings scheme and one folder layout for both apps

Plan: [PLAN_settings-layout.md](PLAN_settings-layout.md). Branch: `agent-settings-layout` (from `agent-station-map`).

## Now
T3 (implementer) (image, compose, dev setup). Until T3 the dev containers stop at start (compose still sets APP_ENV and mounts nuki's file).

## Done
- T1 2026-12-16: `core/settings.py`; both apps from the environment only, new names, old names an error, start.sh checks the settings before gunicorn (both exit 3 on a config error; tsp used to exit 4); 842 tests (`44d5018`)
- T2 2026-12-16: `MDB_API_TOKEN` sent as Bearer header by both clients and `--check-api`; 401/403 give a refused-access text; 867 tests (`6848e9f`)

## Open questions

## Notes for the next session
- PLAN_station-map T6 (your map check) and T5 are still open; this plan's T6 replaces the dev env setup there (new names).
- The release order: monitoring_db (locations) first, then this repo's release with all three plans.
