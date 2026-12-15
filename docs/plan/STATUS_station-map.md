# Status: station header with a satellite map on the tab page

Plan: [PLAN_station-map.md](PLAN_station-map.md). Branch: `agent-station-map` (from `agent-tsp-tabs`, created on approval).

## Now
T3: the station header (implementer). monitoring_db: T2 docs, review, then your release.

## Done
- T1 2026-12-15 (dtu_sus_monitoring_db, branch `develop/api/agent-metadata-locations`, its PLAN_metadata-locations): `location` on stations and installations in /api/v1|v2/metadata; 2137 tests OK (`610013e` there)
- T2 2026-12-15: locations read in `core/mdb` (catalogue entries, station entry, station model; malformed -> None); made-up coordinates in nuki's and tsp's fixtures (trim_metadata.py writes them); 787 tests pass (`30d0613`)

## Open questions

## Notes for the next session
- Memory: the host has ~15 GB with little free; run one test suite at a time (monitoring_db's with `--parallel 2`); stop the dev containers not needed (both webapp dev apps and monitoring_db's dev stack were stopped by me 2026-12-15; restart with `docker start webapp-nuki webapp-grl-tsp-dev` and `docker start mdb-timescaledb-dev webapp-monitoringdb-dev mdb-nginx-service`).
- Fixture coordinates are made up (60-72 N); QAA stations sit near 70.6 N instead of ~77 N: fine for tests.
- Your decisions of 2026-12-15: coordinates from the monitoring_db API; header and map on both pages (nuki v3, tsp); current station labelled, others on hover; a Dataforsyningen token as find_artek (`DATAFORSYNINGEN_TOKEN`, visible in the page).
