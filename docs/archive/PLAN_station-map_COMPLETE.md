# Plan: station header with a satellite map on the tab page

Status: **approved (2026-12-15)**. Roadmap: R6 (map insert), R30 (station header). Branch: `agent-station-map` (from `agent-tsp-tabs`). Released together with PLAN_tsp-tabs (your wish: the map before the deploy).

## Goal
1. On the tab page (`core/tabpage`, both nuki v3 and tsp), inside the rounded box around the tabs and above them: a station header. Left: the station name as a headline, its coordinates (WGS84 latitude/longitude, elevation when known) and room for a short site description (none exists yet: hidden until there is one). Right: a rectangular map, at most 1/3 of the box's width.
2. The map shows the satellite photo of Greenland from Dataforsyningen (`gl_satellitfoto`, as find_artek), can be zoomed and panned, and has a marker at the station's borehole/installation location. The other stations the app offers have subdued markers. The current station's marker has a permanent label (station and installation names); the others show their names on hover.
3. The coordinates come from the monitoring_db API (its metadata), so no extra request.

## Current state
- monitoring_db stores locations (`Location`: PostGIS `geometry`, `elevation`, `position_quality`, ...; `Station.location`, `Installation.location` and `RecordingDevice.location`, the latter two inheriting the station's: `effective_location`, `dtu_sus_monitoring_db/app/monitoring_db/models.py:47-170`). The read API returns no location: `/api/v1/metadata` and `/api/v2/metadata` stations have `id, identifier, name, previous_identifiers, projects, installations` only (production checked 2026-12-15).
- find_artek's map (`find_artek_DEVELOP/app-main/publications/static/publications/js/map/find-artek-map-layers.js`, `templates/publications/map.html`): Leaflet 1.9.4, proj4 2.22.0 and proj4leaflet 1.0.2 vendored as static files; map CRS EPSG:3574; `https://api.dataforsyningen.dk/wms/gl_satellitfoto` as WMS, 512 px tiles, the token in the query string (`token=`, browsers can't set headers on tile requests); the token from the env (`FA_DATAFORSYNINGEN_TOKEN`) rendered into the page as a data attribute; without a token no Dataforsyningen layer.
- The tab page: the controls card, then the box with the tabs (`core/tabpage/layout.py`); the loaded station drives the tabs (`loaded` store, T3 of PLAN_tsp-tabs). The catalogue (`PageConfig.catalogue`) lists the stations each app offers, from `/api/v1/metadata` (cached 10 minutes).
- nginx on sus-parcweb01 sets no Content-Security-Policy for the apps (checked in dtu_sus_web_server), so the map images from Dataforsyningen are not blocked.

## Design notes
- **monitoring_db (T1, another repository):** each station in `/api/v1/metadata` and `/api/v2/metadata` gets `location`, each installation its effective `location` (its own, else the station's): `{"lat", "lon"` (WGS84, EPSG:4326, the geometry's centroid if not a point), `"elevation"`, `"position_quality"}` or `null`. Additive, so older clients are unaffected. A monitoring_db plan and release of its own, deployed before this webapp release.
- **Effect on the API:** no new request. `/api/v1/metadata` (all stations, cached 10 min per worker) and `/api/v2/metadata?station=` (per Load, as now) grow by a few numbers per station and installation.
- **Data (T2):** `core/mdb` reads the locations; the catalogue entries carry the station's location (for the other markers), the station entry its own and its installations' (for the current markers and the header). Missing or malformed locations are left out, never an error.
- **Header (T3):** a new component at the top of the tabs' box (`core/tabpage/layout.py`, a `header` card module), filled from the **loaded** station (as the tabs; in nuki's live mode the picked one). Bootstrap grid: text column left, map column right (`col-md-4`, so at most 1/3), stacked on narrow screens (map below the text). The map is rectangular with a fixed aspect ratio (3:2). Before a Load (tsp) the header is hidden.
- **Map (T4):** Leaflet 1.9.4, proj4 2.22.0 and proj4leaflet 1.0.2 copied from find_artek's vendor folder into `core/assets/vendor/` (with their licence files; JavaScript libraries only, about 300 KB, pinned and served by the app instead of a CDN; **the map tiles are not in the image**: the browser fetches them from Dataforsyningen for the part of the map on screen), the same CRS (EPSG:3574) and WMS setup as find_artek, satellite layer only (no layer switcher, overlays, Arctic SDI underlay or coverage clip). A clientside script (`core/assets/stationmap.js`) makes the map once and moves its markers and view when the loaded station changes; it doesn't remake the map on each Load. Markers: `L.circleMarker`; current installations bright (e.g. the page's accent colour) with a permanent tooltip "station / installation", other stations grey, semi-transparent, a hover tooltip with the station name. Zoom and pan as Leaflet's defaults; the view opens centred on the current station (zoom so the installations fit, at least a site-scale zoom). Attribution "© SDFI / Dataforsyningen" as find_artek.
- **Token:** a new env variable `DATAFORSYNINGEN_TOKEN` (same name in both apps), default empty, documented in both env templates; rendered into the page (a data attribute or a store) since the browser needs it; never logged. Without a token the header shows, the map doesn't.
- **Privacy note:** visitors' browsers fetch the map images directly from api.dataforsyningen.dk (their IP address goes to Dataforsyningen), as on find_artek.

## Assumptions
- Coordinates are shown as decimal degrees, 5 decimals (about 1 m), "N"/"W" (e.g. `66.93947° N, 53.67321° W`), with "WGS84" and the elevation (`, 25 m a.s.l.`) when known; the position quality only if it is "Approximate" or "Unknown" (as a note "approximate position").
- A station whose installations share one location gets one marker labelled with the station name and its installations; installations with their own location get their own markers.
- The other markers are the catalogue's stations (what the station dropdown offers), so a public nuki page shows only nuki's masts.
- Site description: a slot in the header, empty and hidden for now; where descriptions will come from (monitoring_db or the app) is left for later (roadmap).
- Fixtures get made-up coordinates near the real sites (no new real station data in the fixtures, R24).
- Clicking another station's marker does nothing (you chose hover labels only).
- The map JavaScript is not run by the tests (as the other clientside code); its Python side (data passed to it, assets served, token handling) is tested, and you check the map in the browser.

## Tasks
### T1. monitoring_db: locations in the metadata
- Files: in `dtu_sus_monitoring_db` (its own plan, its rules): the metadata views/serializers of v1 and v2, `docs/read_api.md`, tests.
- Acceptance: as the design note; `null` without a location; existing fields unchanged; its test suite passes.
- Validation: monitoring_db's tests; dev stack check of `/api/v1/metadata`.
- Agent: you decide (monitoring_db work isn't done from this repository without your go).
- Deployment impact: a monitoring_db release on data02, before this webapp release.

### T2. core/mdb: read the locations
- Files: `core/mdb/api_client.py` (catalogue/station entries), the apps' catalogue functions (`apps/tsp/tabs_page.py`, nuki's), `tests/*/fake_api.py`, fixtures (made-up coordinates), unit tests.
- Acceptance: catalogue entries and the station entry carry locations as in the design notes; missing/malformed locations left out; no new API request (request-count tests unchanged).
- Validation: unit tests.
- Agent: implementer.
- Deployment impact: none.

### T3. The station header (without the map)
- Files: `core/tabpage/layout.py`, a new `core/tabpage/cards/header.py`, callbacks, `core/tabpage/assets/v3.css`, `core/tabpage/texts.py`, `PageConfig` (`station_header: bool`, on for both apps), tests (shared browser emulation).
- Acceptance: the header sits inside the tabs' box above the tabs; headline, coordinates, hidden description slot; follows the loaded station (tsp: hidden before Load; nuki: the picked station); the map column at most 1/3 wide, stacked on narrow screens.
- Validation: unit tests; full suite.
- Agent: implementer.
- Deployment impact: none.

### T4. The map
- Files: `core/assets/vendor/` (Leaflet, proj4, proj4leaflet, licences, copied from find_artek), `core/assets/stationmap.js`, the header card, `PageConfig`/config (`DATAFORSYNINGEN_TOKEN` in both apps' `config.py` and env templates), tests.
- Acceptance: as Goal 2 and the design notes; no map without a token or without coordinates; the token never in logs; assets served under both prefixes.
- Validation: unit tests; full suite on a rebuilt image; dev check in the browser against production (once T1 is deployed there, or against the local dev stack with T1).
- Agent: implementer.
- Deployment impact: new env variable `DATAFORSYNINGEN_TOKEN` for both apps: dtu_sus_web_server's secret env files (vault) and templates.

### T4b. Dev: the token for the tsp dev container (added 2026-12-15; compose change, flagged here)
- Why: the tsp dev container gets its settings only from `compose.develop.yml`'s `environment`; the token must not go into a committed file.
- Change: `compose.develop.yml` service `webapp_grl_tsp`: `env_file: [{path: ./secrets/webapp_grl_tsp.dev.env, required: false}]` (gitignored like nuki's; the file is optional, so nothing changes without it). The compose file's header comment and CROSS_REPO_DEV_README.md say so. nuki needs no change: its dev env files take `DATAFORSYNINGEN_TOKEN=`.
- Deployment impact: none (dev only; the production compose is in dtu_sus_web_server).
- Agent: you (main session).

### T5. Review and docs
- Files: CLAUDE.md, README, roadmap.
- Agent: you (main session).

### T6. Your steps
- Put a Dataforsyningen token into your dev env files (`secrets/webapp_nuki.dev*.env`, the tsp dev env) and check the header and map in dev.
- Deploy monitoring_db's T1 release on data02.
- dtu_sus_web_server: `DATAFORSYNINGEN_TOKEN` in both apps' secret env files.
- Then the release of PLAN_tsp-tabs and this plan together (fast-forward of `develop/main` with your permission, tag, `build_image.sh`, deploy).

## Out of scope
- Layer switcher, topographic map, overlays, the Arctic SDI underlay outside Greenland.
- Selecting a station by clicking its marker; a map as the entrance to the stations (roadmap, with the QR links).
- Site descriptions and photos (R7).
- The v1 tsp page and nuki's v2 page.
