# Status: station header with a satellite map on the tab page

Plan: [PLAN_station-map.md](PLAN_station-map.md). Branch: `agent-station-map` (from `agent-tsp-tabs`, created on approval).

## Now
T6 (yours): the map check in dev on the local monitoring_db (it has locations for all 44 stations; production gets them with the monitoring_db release): put `DATAFORSYNINGEN_TOKEN=` into `secrets/webapp_nuki.dev.env` and `secrets/webapp_grl_tsp.dev.env`, then recreate the dev apps. Then T5 (review, docs) and the releases (monitoring_db first).

## Done
- T3, T4 2026-12-15: station header (headline, coordinates, hidden description) and satellite map (Leaflet/proj4/proj4leaflet vendored from find_artek, EPSG:3574, gl_satellitfoto, token in a store, map files linked only with a token; v2 ignores them); `DATAFORSYNINGEN_TOKEN` in both apps; 823 tests pass (`c710fc8`)
- T4b 2026-12-15: optional `secrets/webapp_grl_tsp.dev.env` for the tsp dev container (compose.develop.yml; CROSS_REPO_DEV_README) (see commit)
- T1 2026-12-15 (dtu_sus_monitoring_db, branch `develop/api/agent-metadata-locations`, its PLAN_metadata-locations): `location` on stations and installations in /api/v1|v2/metadata; 2137 tests OK (`610013e` there; review fixes `1b92160`: unknown position_quality / NaN elevation give null; 2142 tests OK)
- T2 2026-12-15: locations read in `core/mdb` (catalogue entries, station entry, station model; malformed -> None); made-up coordinates in nuki's and tsp's fixtures (trim_metadata.py writes them); 787 tests pass (`30d0613`)

## Open questions

## Notes for the next session
- T3/T4 choices to confirm in your check: the mouse wheel zooms the map only after a click on it (page scrolls past otherwise); tsp's headline is the dropdown label ("id · name"); coordinates line from the station's location, else the first installation's; one marker zooms to 13, several fit with max 15.
- `.gitattributes` still lists `apps/nuki/v2/assets/bootstrap.min.css` (stale since core/assets); small cleanup for R26.
- Memory: the host has ~15 GB with little free; run one test suite at a time (monitoring_db's with `--parallel 2`); stop the dev containers not needed (both webapp dev apps and monitoring_db's dev stack were stopped by me 2026-12-15; restart with `docker start webapp-nuki webapp-grl-tsp-dev` and `docker start mdb-timescaledb-dev webapp-monitoringdb-dev mdb-nginx-service`).
- Fixture coordinates are made up (60-72 N); QAA stations sit near 70.6 N instead of ~77 N: fine for tests.
- Your decisions of 2026-12-15: coordinates from the monitoring_db API; header and map on both pages (nuki v3, tsp); current station labelled, others on hover; a Dataforsyningen token as find_artek (`DATAFORSYNINGEN_TOKEN`, visible in the page).
