# webapp_grl_tsp

Two Dash apps that read the monitoring_db read API, built as **one image**:

- **nuki** (`apps/nuki/`): the Nukissiorfiit monitoring stations (ground temperatures,
  inclination, weather, battery voltage), served at `/app/nuki/` (public).
- **tsp** (`apps/tsp/`): thermal state of permafrost (TSP) in Greenland, borehole ground
  temperatures and trumpet curves, served at `/app/tsp/` (behind nginx basic auth in
  production).

The env variable `APP` (`nuki` or `tsp`, no default) selects the app a container runs. Both
run on `sus-parcweb01` (`arctic.sustain.dtu.dk`), deployed from dtu_sus_web_server. Neither
has database access of its own: all data comes over HTTP from the monitoring_db API.

Until 2026-12 the tsp app had a repository of its own (webapp_grl_tsp, its old README is at
`docs/archive/tsp/README_webapp_grl_tsp.md`), and this repository was webapp_nukissiorfiit
(image `webapp_nuki`, code in `app/`). The merged repository took the name webapp_grl_tsp;
the local folder may still be called webapp_nukissiorfiit.

## TODO list (nuki)
[x] Date range does not seem to go beyond 2025-01-30?? This seems to be related to session persistence. (phase 1: no date persistence, the range and its limits follow the logger; checked against the local backend 2026-11-15)
[x] Filtering of data should include all datapoints on the last date of th  e daterange 
[x] New graph with temperature as a function of depth. A slider should allow user to iterate through the entire date range. Should plot the daily average at each sensor depth. (`/app/nuki/`: profile with day slider)
[x] Something is wrong with the table of measurements, it doesn't show timestamps (phase 2 page: the table is replaced by the Excel download, with timestamps)
[x] Inclinations in 3 separate but linked axes, so that variations are visible (individual scales) (phase 2 page: one row per inclination angle, own y scale, linked x axes)
[] Map insert with location of station (grab location from station table in database) (roadmap R6)
[] Photo of station (we will have to discuss how to best implement this) (roadmap R7)
[x] Link the zooming in all axes (zoom in one axis should zoom in all axes – I know this is possible) (phase 2 page: one figure with shared x axes)
[x] Some sort of indication that “I am working on it…” when data is being updated (Low priority, now that we have fast updates) (phase 2 page: loading spinners, download button disabled while running)
[x] Graph of battery voltage (Maybe move to less prominent location?)

## Notes
- ***2025-08-29:*** Unpinned requirements let an automatic rebuild upgrade packages, and the app then ran in async mode, which broke its Django ORM calls (fixed then with `sync_to_async()`). Since then the dependencies are hash-locked (see "Dependencies"), and since 2026.5 the app has no database access of its own: all data comes from the monitoring_db API (`apps/nuki/v2/api_client.py`); the Django and InfluxDB code was removed in 2026-12 (roadmap R3).
- ***2026-11-15:*** The app is being moved from the monitoring_db API v1 to v2 (docs/archive/PLAN_api-v2_COMPLETE.md). Phase 1 keeps the page and adds a logger selector (Tekbox / Campbell CR350 per mast); a new page will be developed side by side at /app/nuki/v2/ (since the switch-over it is served at /app/nuki/ and the classic page is gone; /app/nuki/v2/ redirects).
- ***2026-12-12:*** Repository merge: webapp_grl_tsp (the tsp app, with its history) and this repository became one repository and one image (`docs/archive/PLAN_repo-merge_COMPLETE.md`). The code moved from `app/` to `apps/nuki/` and `apps/tsp/`, the shared code to `core/`, the locks to `requirements/`.

## Layout

| Path | What |
|---|---|
| `apps/nuki/` | The nuki app (import root of its process): `app.py` (Flask server, mounts the Dash pages; `gunicorn app:server`), `config.py` (settings from `secrets/.env.<APP_ENV>`), `v2/` (the page at `/app/nuki/`), `v3/` (nuki's configuration of the tab page at `/app/nuki/v3/`, under construction). See "The nuki page". |
| `apps/tsp/` | The tsp app (import root of its process): `app.py` (one Flask server with two pages), `tabs_page.py` (the tab page at `/app/tsp/`), and the flat modules of the previous page at `/app/tsp/v1/` (`layout.py`, `callbacks.py`, `figures.py`, `api_client.py`, `rawseries.py`, `config.py`, `texts.py`, `assets/`). See "The tsp app". |
| `core/` | Code shared by both apps, imported as `core.<module>` (`/app` is on `PYTHONPATH`): `trumpet.py` (the daily aggregates and the annual trumpet statistics, pypf method); `mdb/` (the monitoring_db API client and what it feeds: `api_client.py`, `rawseries.py`, `join.py`, `profile.py`, `download.py`, `figures.py`, `controls.py`, `layout.py`, `texts.py`); `tabpage/` (the tab page framework: tabs, cards, plots, layout, callbacks, the URL query and links; the app's settings are a `PageConfig`, `pageconfig.py`); `assets/` (Bootstrap, `style.css`, `profile.js`, served by both nuki's v2 page and the tab pages). |
| `requirements/` | `requirements.in`, `requirements-dev.in` and their hash locks `requirements.txt`, `requirements-dev.txt` (one set for the image). |
| `scripts/start.sh` | The image's command: reads `APP` and runs gunicorn in `/app/apps/$APP` with that app's settings (`--dev`: development settings with `--reload`; `--check-api`: one GET of the app's API metadata URL from its own settings, exit 0 only on 200, used by the deploy post-checks). |
| `scripts/compile_lock.py` | Writes the lock files (see "Dependencies"). |
| `Dockerfile` | Stages `runtime`, `dev`, `prod` (prod last: what a release ships). |
| `compose.pins.env` | Base image digest (`WEBAPP_PYTHON_IMAGE`) and uv version (`WEBAPP_UV_VERSION`). |
| `compose.develop.yml` | Development stack for both apps (see "Development"). |
| `webapp_nuki.env.example`, `webapp_grl_tsp.env.example` | The env variables of each app, with their defaults. |
| `tests/run.sh` | The test suite of both apps and the image. Run by the release build. |
| `tests/nuki/`, `tests/tsp/` | Per app: `unit/` (unittest), `fake_api.py` (stub of the monitoring_db API), `fixtures/`, `smoke_check.py`; tsp also `dash_page.py` (drives the page through its callbacks over HTTP) and `unit/test_tabs_page.py` (the tab page). |
| `tests/core/unit/` | Unit tests of `core/` (the API client and its helpers, the tab page framework and its links; they read the recorded payloads in `tests/tsp/fixtures/`). |

The image: user `webapp` (uid/gid 30000), port 8050, HEALTHCHECK on `/app/$APP/`, command
`/app/start.sh`. gunicorn settings per app (in `scripts/start.sh`): nuki 4 sync workers,
`--timeout 120`; tsp 2 gthread workers x 4 threads, `--timeout 120`, `--preload`.

## Release build and tests

Releases are built from a tag on `develop/main` (year-based: `2027.1`, `2027.2`, ...) by
`scripts/build_image.sh` in dtu_sus_web_server (see its `docs/deploy/releases.md`); the first
release of the merged repository is `2027.1`:

```bash
scripts/build_image.sh webapp_grl_tsp https://github.com/tingeman/webapp_grl_tsp.git 2027.1
```

dtu_sus_data02 has a copy of the script that is only for images deployed to data02; don't use
it for these apps. It runs a plain `docker build` of the checkout (no target, no build args:
the last stage, `prod`, ships) and then `bash tests/run.sh <image>`; no bundle is written
unless the tests pass. The one image serves both apps; the deployment runs it once per app
with `APP=nuki` and `APP=tsp`.

### Dependencies (lock file)

- Direct dependencies: `requirements/requirements.in` (production, both apps),
  `requirements/requirements-dev.in` (ipython, ipdb, matplotlib-inline; only in the `dev`
  stage, compiled with `requirements.txt` as constraint, so it never changes a production
  version).
- Locks: `requirements/requirements.txt` and `requirements/requirements-dev.txt`, all
  transitive packages with hashes. The Dockerfile installs them with
  `pip install --require-hashes`.
- Compile them after editing an `.in` file (needs Docker and Python 3.8+ on the workstation;
  uv runs in a container of the pinned Python image, from `compose.pins.env`):

```bash
python scripts/compile_lock.py                    # keep the locked versions, add/remove what changed
python scripts/compile_lock.py --package dash     # upgrade one package (repeatable)
python scripts/compile_lock.py --upgrade --exclude-newer 2026-11-01   # upgrade all, with a cooldown
```

- Base image: `ARG PYTHON_IMAGE` in the Dockerfile and `WEBAPP_PYTHON_IMAGE` in
  `compose.pins.env` hold the same `python:<version>-slim@sha256:<digest>` (a test checks
  it). To update, change both (`docker buildx imagetools inspect python:3.13-slim`) and
  recompile the locks. The uv version of `compile_lock.py` is `WEBAPP_UV_VERSION`.

### Build and test locally

```bash
docker build -t webapp_grl_tsp:local .
bash tests/run.sh webapp_grl_tsp:local                                 # full suite (what the release build runs)
bash tests/run.sh --quick webapp_grl_tsp:local                         # skip the smoke tests (container start)
TEST_FILTER='^nuki:unit:' bash tests/run.sh webapp_grl_tsp:local       # only nuki's unit tests
TEST_FILTER='^tsp:' bash tests/run.sh webapp_grl_tsp:local             # everything of tsp
TEST_FILTER='^(nuki|tsp|core):unit:' APP_SRC=. bash tests/run.sh webapp_grl_tsp:local   # all unit tests, on the checkout
```

- Test names start with `nuki:`, `tsp:`, `core:` (the shared package) or `image:` (the image
  as a whole); `TEST_FILTER` is an extended regular expression matched against them.
- Layers: unit (`tests/<app>/unit/`, `tests/core/unit/`; unittest, one container per suite,
  `--network none`), image checks (user, packages, no dev tools, start command, healthcheck,
  base image pin, stage order) and smoke tests (the image started with its own command and
  `APP=<app>` next to its stub API on a private `--internal` network).
- `APP_SRC=.` (the checkout root) copies the checkout's `apps/` and `core/` into the unit and
  smoke containers, so a code change is tested without rebuilding; rebuild after a change to
  `requirements/`, `scripts/start.sh` or the Dockerfile.
- The tests use stubs of the monitoring_db API (`tests/nuki/fake_api.py`,
  `tests/tsp/fake_api.py`, fixtures in `tests/<app>/fixtures/`) and dummy settings; no
  secrets, no network. Output: one `PASS:`/`FAIL:` line per test, then
  `ALL <n> TESTS PASSED` (exit 0) or `<m> OF <n> TESTS FAILED` (exit 1). Details in the
  header of `tests/run.sh`.

### Development (dev stage)

The Dockerfile has three stages: `runtime` (the production image), `dev` (runtime plus
IPython/ipdb from `requirements/requirements-dev.txt` and sudo; command `/app/start.sh --dev`:
gunicorn with `--reload`, one worker, `--timeout 0`) and `prod` (= runtime). Releases run a
plain `docker build`, which builds the last stage, `prod`, only: the dev tools never reach a
release, and `prod` must stay last.

`compose.develop.yml` (project `webapp_dev`) runs both apps from one build of the dev stage
(image `webapp_grl_tsp:dev`), against the monitoring_db dev API on the workstation
(`localhost:8099`, reached as `host.docker.internal:8099`; see `CROSS_REPO_DEV_README.md`):

```bash
docker compose -f compose.develop.yml up -d --build                   # both apps
docker compose -f compose.develop.yml up -d --build webapp_nuki       # one app only (or webapp_grl_tsp)
docker compose -f compose.develop.yml logs -f webapp_grl_tsp
docker compose -f compose.develop.yml down
docker compose -f compose.develop.yml up -d --build nginx_nuki webapp_nuki   # with nginx (ports 80/443, profile nginx)
```

- nuki: `http://localhost:8050/app/nuki/` (container `webapp-nuki`); tsp:
  `http://localhost:8052/app/tsp/` (the tab page; the previous page is `/app/tsp/v1/`;
  container `webapp-grl-tsp-dev`).
- `compose.develop.prodapi.yml` (override, PLAN_tsp-tabs T6b): both apps read the production
  monitoring_db API over the VPN instead of the local stack, for checks with real data:
  `docker compose -f compose.develop.yml -f compose.develop.prodapi.yml up -d --build`
  (see `CROSS_REPO_DEV_README.md`).
- Code reload: `./apps` and `./core` are mounted over `/app/apps` and `/app/core`, so saving a
  `.py` file restarts the worker (gunicorn polls the files; works on bind mounts from
  Windows). No rebuild needed.
- ipdb: put `import ipdb; ipdb.set_trace()` in the code, trigger it in the browser, then
  `docker attach webapp-nuki` (or `webapp-grl-tsp-dev`) to get the prompt (the services have
  `stdin_open` and `tty`). Detach with Ctrl-P Ctrl-Q; Ctrl-C would stop the container.
  `--timeout 0` keeps gunicorn from killing the worker while it waits at a breakpoint.
- Rebuild (`--build`) after a change to `requirements/*.txt` or the Dockerfile.
- nuki's env file comes from `secrets/webapp_nuki.dev.env` (variables in
  `webapp_nuki.env.example`), mounted as `/app/apps/nuki/secrets/.env.development`; docker
  creates the empty mount point `apps/nuki/secrets/` in the checkout, which git ignores. tsp
  needs no env file: its settings are in `compose.develop.yml` (variables in
  `webapp_grl_tsp.env.example`).
- `.devcontainer/` (VS Code "Reopen in Container") uses the same dev stage with a shell; start
  an app in it with `/app/start.sh --dev` (see `.devcontainer/compose.devcon.yml`).

## The nuki page (`/app/nuki/`)

The page is served at `/app/nuki/`; the classic page and its API v1 code were removed at the
switch-over (`docs/archive/PLAN_v2-switchover_COMPLETE.md`). The old URLs under `/app/nuki/v2/` answer 301 to the new
ones, and the V0.1 review page is at `/app/nuki/v0p1-review/`. Design: `docs/archive/PLAN_api-v2_COMPLETE.md`
("Phase 2 design").

Settings: `apps/nuki/config.py` reads `apps/nuki/secrets/.env.<APP_ENV>` (`APP_ENV`
default `development`); in the image `apps/nuki/secrets` links to `/app/secrets`, where the
deployment mounts `.env.production`. The variables (`BACKEND_API_BASE_URL` and others) are
documented in `webapp_nuki.env.example`.

What it shows:

- **Mast and logger selectors.** The masts come from the API's v1 metadata after the page
  has loaded; a mast's loggers from the v2 metadata of its stations when it is chosen. The
  client keeps the metadata 10 minutes, serves older metadata while it refreshes it in the
  background, and warms up the other masts' metadata in the background, one request at a
  time. The logger defaults to the one with the latest data; for a mast with two or more
  loggers the last option is **All loggers**, which joins the loggers of one station into
  one series per depth or sensor (a change of logger is marked by a dashed line). The date
  range follows the logger's first and last day.
- **Daily / Full.** Daily (default) draws the daily mean of each series with a band from the
  daily minimum to the daily maximum. Full draws the raw measurements thinned to about 2000
  points per series. A Full period is at most one year (a longer range loads the year up to
  its end date, and the info line says so). Zooming in Full loads the visible window at full
  resolution; Reset (autoscale) loads the stored range again.
- **One linked figure.** Ground temperature (one line per depth), air temperature, relative
  humidity, barometric pressure (kPa), each inclination angle (own y scale), compass heading,
  sensor temperature and battery voltage, one row each with its own legend; the x axes are
  shared, so a zoom in one row zooms all rows.
- **Ground temperature profile.** Below the figure: a day slider over the loaded days (its
  tooltip shows the date), and the envelope: the day's minimum and maximum, the annual
  envelope (the 365 days up to the chosen day, trumpet curves as in the tsp app, from
  `core/trumpet.py`), or both. Moving the slider or changing the envelope makes no API request.
- **Excel download.** Its own year and logger selectors (**All** loggers as a separate
  checklist). The file (`nuki_<mast>_<from>-<to>.xlsx`) has an `Info` sheet (mast, years, download
  time, the sources, one row per column with its unit, depth and API key) and, per logger, a
  full sheet (raw measurements) and a daily sheet (mean, min, max and count per day). Loggers
  are fetched one after the other. The download stops with "Download too large" when it has
  used `DOWNLOAD_TIME_BUDGET_S` (default 75 s; no partial file is written), and the button is
  disabled while a download runs.

Module map of `apps/nuki/v2/`:

- `__init__.py`: creates the second Dash app on the Flask server of `apps/nuki/app.py` (`create_app`), with its own layout and callbacks; its assets folder is `core/assets/`.
- `layout.py`: the page layout and its component ids; it makes no API call.
- `callbacks.py`: the callbacks (catalogue, selectors, load, zoom, profile, download), registered on the phase 2 app only.
- `texts.py`: all wording of the page in one place.
- `v0p1_review/`: the V0.1 review page's static files.
- The API client, the joins, the profile store, the figures, the Excel download and the thinning of the raw series moved to `core/mdb/` (PLAN_tsp-tabs T1; `api_client.py`: the client for this page and the v3 page, catalogue, `/daily`, `/raw`, time budget). The daily aggregates and the annual envelope come from the shared `core/trumpet.py` (until the merge a verbatim copy of webapp_grl_tsp's `app/trumpet.py`; now one module for both apps).
- `apps/nuki/v3/`: nuki's configuration (`PageConfig`) of the tab page at `/app/nuki/v3/`, under construction (see "v3 page" below).

### v3 page (under construction)

Served at `/app/nuki/v3/`, with `noindex`. Both pages carry an under-construction banner that
links to the other layout ("Try the V3 layout" / "Try the V2 layout"); the main page stays v2.

- **Controls:** the same as the main page (mast, logger, period, Daily / Full).
- **One tab per installation** of the station, below the controls. Boreholes get the ground
  temperature time series, the profile with a day slider and the annual trumpet plot; masts and
  other kinds get line plots of every series.
- **Profile and trumpet** sit side by side on wide screens (stacked when narrow), with aligned
  depth axes. The trumpet loads the installation's whole daily record once per logger choice,
  after the tab has loaded: a slider picks the hydrological year (1 August to 31 July;
  incomplete years greyed, with their coverage in the info line), a switch picks daily means or
  daily extremes, and the chosen year shows as a grey band in the time series. "Show values"
  folds out the numbers under each plot.
- **Full per tab:** Full shows the last year of the tab's own data in the chosen period. If the
  tab has less than a year there, it loads only those days on a one-year axis starting at the
  first day (the info line says so). Daily shows the whole period on every tab.
- **Recording devices tab:** a device picker, the health sensors and the sensors without an
  installation.
- **Compare with…:** the time series cards have a picker that adds a linked row with one or two
  other series of the station.
- **Station download** below the tabs.

Code: the page is the shared tab page, `core/tabpage/` (`tabs.py`, `cards/`, `plots/`: pure
figure builders, with the plot sizes and font sizes in `plots/style.py`; `layout.py`,
`callbacks.py`, `texts.py`; the app's settings are a `PageConfig`, `core/tabpage/pageconfig.py`).
`apps/nuki/v3/__init__.py` is nuki's configuration and the `create_app` call. Data access is in
`core/mdb/api_client.py`. Plans: `docs/archive/PLAN_v3-layout_COMPLETE.md`,
`docs/archive/PLAN_v3-trumpet_COMPLETE.md`; the tab page's plan: `docs/plan/PLAN_tsp-tabs.md`.

## The tsp app (`/app/tsp/`, `/app/tsp/v1/`)

Thermal state of permafrost (TSP) in Greenland: borehole ground temperatures (daily time
series and trumpet curves per hydrological year) from the monitoring_db read API. Ported from
the former webapp_grl_tsp repository; its README (history, measured test times) is kept at
`docs/archive/tsp/README_webapp_grl_tsp.md`, and its plans at `docs/archive/tsp/`.

Two pages, both served by one Flask server (`apps/tsp/app.py`):

- **`/app/tsp/`: the tab page** (`apps/tsp/tabs_page.py`, the shared `core/tabpage/` with tsp's
  configuration). Controls (station, logger, period, Daily/Full) and a **Load** button; nothing
  is fetched before Load. Below them one tab per installation of the station, a Recording
  devices tab and the station download, as on nuki's v3 page. Links `?st=<station>`,
  `?in=<installation>` and the printed QR codes' `?n=<identifier>` load a view at once. The
  address bar holds the loaded selection.
- **`/app/tsp/v1/`: the previous version** (`/app/tsp/v1` redirects there), described below. It
  has the timing panel and the trumpet's per-depth table, which the tab page does not.

The v1 page does:

- **Borehole and logger**: the boreholes are the stations of `/api/v1/metadata` with a logger
  that has `GroundTemperature` sensors at or below the surface (`relative_z <= 0`); a
  borehole with one logger preselects it. A logger without a serial is selected by its
  deveui alone (the API cannot combine a deveui with a station).
- **Period**: default the last `TSP_DEFAULT_YEARS` hydrological years (1 August to 31 July)
  up to today; the date picker goes back to `TSP_EARLIEST`. **Load** requests
  `/api/v2/measurements/daily` for the period in chunks of `MDB_API_CHUNK_YEARS` years, at
  most `MDB_API_MAX_PARALLEL` at once; **Full record** sets the period to
  `TSP_EARLIEST`..today and loads it. A period without data says so and points to Full
  record (the oldest boreholes, KAN-OBO-B/-H, have data only 1967-1976).
- **Time series**: the daily mean per sensor, coloured by depth, lines broken at gaps of more
  than 7 days (sparse old records get markers), hover with the day's min and max, a band
  for the selected year, "All on"/"All off".
- **Daily switch** (above the time series): on shows the daily means. Off shows every
  measurement at the logging frequency, from `/api/v2/measurements/raw` (the period in chunks
  of `MDB_API_RAW_CHUNK_YEARS` years, default 1). Where the measurements are dense, the
  series is thinned to the min and max per time bin, at most 2000 points per sensor, and the
  label under the graph says "Thinned: min/max per ~<bin>"; otherwise it says "All
  measurements". Zooming re-fetches the visible window. The trumpets always use the daily data.
- **Trumpet curve** (pypf style): max, min and average versus depth for the year chosen with
  the slider, in "daily means" (pypf, default) or "daily extremes" mode, active layer and
  permafrost shading at the ALT, legend with hole, period, ALT, T(zaa) and the coverage of
  incomplete years; a table of the year's values per depth. Slider and mode redraw from the
  data already in the page: no API request.
- **Load timing**: click to plots drawn, API wall time, sum of the request times, requests,
  days, sensors, payload, processing.
- The app shows the values as the API serves them (API defaults: calibrated, masked values
  left out); it never applies calibrations or corrections itself. Problems (API down,
  timeout, API errors, no data) are a message on the page and one log line.

Modules of `apps/tsp/` (imported as top-level modules from that directory; gunicorn runs
`app:server` there):

- `config.py`: settings from environment variables (documented in `webapp_grl_tsp.env.example`).
- `app.py`: `create_server(settings)` builds the Flask server with both pages; the production
  app is `server` (gunicorn).
- `tabs_page.py`: the tab page at `/app/tsp/`: tsp's `PageConfig` (Load button, the borehole
  list, the default period, texts) and its API client (`core/mdb/api_client.py`, with tsp's
  settings).
- The v1 modules (`/app/tsp/v1/`):
  - `api_client.py`: the read API: metadata (cached 10 min), chunked parallel daily and raw
    requests, errors as user messages; the borehole/logger list.
  - `rawseries.py`: parses raw payloads and thins them to min/max per time bin.
  - `figures.py`: Plotly figures in the pypf style (time series, trumpet).
  - `layout.py`, `callbacks.py`: the page (component ids in `layout.py`'s docstring) and its
    callbacks (data flow in `callbacks.py`'s docstring).
  - `texts.py`: every text the pages show (English), for a later translation.
  - `assets/`: `bootstrap.min.css` (vendored, see "Third-party files") and `style.css`, served
    under `/app/tsp/v1/assets/`.
- The trumpet computation is the shared `core/trumpet.py` (interface in its module docstring).
- The tab page's assets (`core/tabpage/assets/`, `core/assets/`) are served under `/app/tsp/assets/`
  and `/app/tsp/base/`.

Settings: all from the container environment; `webapp_grl_tsp.env.example` lists them with
their defaults. Only `MDB_API_BASE_URL` is required: the root under which `/api/v1/metadata`
and `/api/v2/measurements/...` live (production `http://<data02-host>/mdb`). `MDB_API_MAX_RETRIES`
(default 2) is the number of retries of connection errors in the tab page's client (v1's client
does not retry). A missing or
invalid value stops the app at start with one log line, `Configuration error: <variable> ...`,
and exit code 4; with `--preload` this happens before any worker starts, so the container
never becomes healthy and no broken page is served.

## Third-party files

- `core/assets/bootstrap.min.css` (`/app/nuki/assets/`, and the tab pages' `base/` for
  `/app/nuki/v3/` and `/app/tsp/`) and `apps/tsp/assets/bootstrap.min.css` (tsp's v1 page,
  `/app/tsp/v1/`): Bootstrap **5.3.8**, unchanged, two identical copies, downloaded from
  `https://cdn.jsdelivr.net/npm/bootstrap@5.3.8/dist/css/bootstrap.min.css`
  (2026-11-10, 232111 bytes, MIT licence in its header). Integrity
  `sha384-sRIl4kxILFvY47J16cr9ZwB07vP4J8+LH7qKQnuqkuIAvNWLzeN8tE5YBujZqJLB` (the SRI
  published by getbootstrap.com for 5.3.8), sha256
  `d85327d99c7a3ee1f9b5d0500d1370acea3ad2db39c163c2f51f232baedbdede` (equal to jsDelivr's
  package listing; a unit test checks nuki's copy). `.gitattributes` keeps both
  byte-identical (`-text`). Each app serves its copy itself (`core/assets/` for nuki's v2 page
  and the tab pages, `apps/tsp/assets/` for v1), so the pages need no CDN. To update: download the new file, check its
  hash against the published SRI, replace both copies and update this paragraph, the hash in
  `tests/nuki/unit/test_v2_page.py` and the headers of both `style.css` files (`core/assets/`
  and `apps/tsp/assets/`).
  dash-bootstrap-components 2.0 supports Bootstrap 5.3.
- plotly.js and the Dash renderer come from the installed Python packages (`serve_locally`).

## Installation

Clone the repository. The apps run in Docker only: the dependencies are installed from the
hash-locked `requirements/requirements.txt` inside the image (see "Dependencies"), so there is
no local `pip install` step. Local runs need a monitoring_db backend
(`CROSS_REPO_DEV_README.md`), and nuki also the dev env file `secrets/webapp_nuki.dev.env`
(variables in `webapp_nuki.env.example`). Start them as in "Development".
