# Status: one settings scheme and one folder layout for both apps

Plan: [PLAN_settings-layout_COMPLETE.md](PLAN_settings-layout_COMPLETE.md). Branch: `agent-settings-layout` (from `agent-station-map`).

## Now
Finished 2026-12-16: released in 2027.2 (tag on `develop/main`, `e7070e4`), deployed and checked on sus-parcweb01 with monitoring_db 2026.12; deferred items are in the roadmap (see its "Finished plans").

## Done
- T7 2026-12-16: monitoring_db 2026.12 and webapp_grl_tsp 2027.2 built, published and pinned (data02 `c8741e2`, dtu_sus_web_server `c980cda`); dtu_sus_web_server `3988d86` (nuki with compose `env_file:`, no forced recreate, docs); vault env files with the new names (you); deployed and checked by you
- T6 2026-12-16 (you): both dev env files with the new names, leftovers deleted; the four URLs work on the local monitoring_db (nuki's first 404 was a URL on the dev nginx port 8081 without `/mdb`; fixed to 8099)
- T1 2026-12-16: `core/settings.py`; both apps from the environment only, new names, old names an error, start.sh checks the settings before gunicorn (both exit 3 on a config error; tsp used to exit 4); 842 tests (`44d5018`)
- T2 2026-12-16: `MDB_API_TOKEN` sent as Bearer header by both clients and `--check-api`; 401/403 give a refused-access text; 867 tests (`6848e9f`)
- T3 2026-12-16: image without /app/secrets and the link; `env_file:` (required) for both dev apps and the dev container; prodapi override sets only `MDB_API_BASE_URL`; `compose.prod.yml` removed; dotenv/pydantic/pydantic-settings no longer direct (still transitive via dash); image checks for no secrets folder; 869 tests (`ee44acd`)
- T4 2026-12-16: `apps/<app>/{app,config,tabpage}.py`, nuki `v2/` and tsp `v1/` packages (git mv), R26 (b) stale paths; 869 tests (`665694d`)
- T4b 2026-12-16: tsp's tab page without v1 imports (`apps/tsp/stations.py`, `apps/tsp/texts.py`); AST test; 875 tests (`25a4edd`)
- T5 2026-12-16: `docs/development.md`; `CROSS_REPO_DEV_README.md` removed; README, CLAUDE.md, templates, agents updated; 830 unit tests (`c2cc904`)

## Open questions

## Notes for the next session
- When v1 is retired: remove the footer link `V1_URL` in `apps/tsp/tabpage.py`; rename the logger `tsp.api` in `apps/tsp/stations.py` to `tsp.stations`.
- T5: the devcontainer header names the env file from the repo root, the env_file path is relative (`../secrets/...`): reword. Tell developers that `docker compose -f compose.develop.yml` needs both dev env files to exist, even for one service.
- PLAN_station-map T6 (your map check) and T5 are still open; this plan's T6 replaces the dev env setup there (new names).
- The release order: monitoring_db (locations) first, then this repo's release with all three plans.
