# webapp_grl_tsp

Thermal state of permafrost (TSP) in Greenland: a Dash app that plots borehole ground
temperatures (daily time series and trumpet curves per hydrological year) from the
monitoring_db read API. Served at `/app/tsp/` on arctic.sustain.dtu.dk, deployed from
`dtu_sus_web_server` (`ansible/playbook_install_webapp_grl_tsp.yml`).

Plan and status: `dtu_sus_web_server/docs/plan/PLAN_tsp-app.md`.

## What the page does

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
- **Daily switch** (above the time series): on shows the daily means, as before. Off shows
  every measurement at the logging frequency, from `/api/v2/measurements/raw` (the period in
  chunks of `MDB_API_RAW_CHUNK_YEARS` years, default 1). Where the measurements are dense, the
  series is thinned to the min and max per time bin, at most 2000 points per sensor, and the
  label under the graph says "Thinned: min/max per ~<bin>"; otherwise it says "All
  measurements". Zooming re-fetches the visible window, so a short enough window shows every
  measurement. The trumpets always use the daily data.
- **Trumpet curve** (pypf style, as the owner's poster figures): max, min and average versus
  depth for the year chosen with the slider, in "daily means" (pypf, default) or "daily
  extremes" mode, active layer and permafrost shading at the ALT, legend with hole, period,
  ALT, T(zaa) and the coverage of incomplete years; a table of the year's values per depth.
  The axes stay fixed while sliding (x per mode over the loaded years, y to the deepest
  depth + 5 %). Slider and mode redraw from the data already in the page: no API request.
- **Load timing**: click to plots drawn (measured in the browser), API wall time, sum of the
  request times, requests (with a per-request list), days, sensors, payload, processing.
- The app shows the values as the API serves them (API defaults: calibrated, masked values
  left out); it never applies calibrations or corrections itself. Problems (API down,
  timeout, API errors, no data) are a message on the page and one log line.

## Layout

| Path | What |
|---|---|
| `app/` | The app. Modules are imported as top-level modules, working directory `/app`; gunicorn runs `app:server`. |
| `app/config.py` | Settings from environment variables (documented in `webapp_grl_tsp.env.example`). |
| `app/app.py` | `create_app(settings)` and the production app (`server` for gunicorn). |
| `app/api_client.py` | The read API: metadata (cached 10 min), chunked parallel daily requests, errors as user messages; the borehole/logger list. |
| `app/trumpet.py` | Pure computation (numpy, no Dash): daily API payloads to time-series arrays and per-year trumpet statistics (pypf method). Interface in its module docstring. |
| `app/figures.py` | Plotly figures in the pypf style (time series, trumpet). |
| `app/layout.py`, `app/callbacks.py` | The page (component ids in `layout.py`'s docstring) and its callbacks (data flow in `callbacks.py`'s docstring). |
| `app/texts.py` | Every text the page shows (English), for a later translation. |
| `app/assets/` | `bootstrap.min.css` (vendored, see "Third-party files") and `style.css`, served under `/app/tsp/assets/`. |
| `app/requirements.in`, `app/requirements-dev.in` | Direct dependencies (production, dev tools). |
| `app/requirements.txt`, `app/requirements-dev.txt` | Hash locks, written by `scripts/compile_lock.py`. |
| `Dockerfile` | Stages `runtime`, `dev`, `prod` (prod last: what a release ships). |
| `compose.pins.env` | Base image digest (`TSP_PYTHON_IMAGE`) and uv version (`TSP_UV_VERSION`). |
| `compose.develop.yml` | Development stack (dev stage, `./app` mounted, auto-reload). |
| `tests/run.sh` | The test suite: unit, image and smoke layers. Run by the release build. |
| `tests/fixtures/` | Recorded API payloads for the tests, `record.py` to re-record them; provenance in its README. |
| `tests/fake_api.py` | Stand-in for the read API (fixtures, error shapes, request log, forced errors, delays). |
| `tests/dash_page.py` | A minimal "browser" for the tests: drives the page through its callbacks over HTTP. |

## Settings

All settings come from the container environment; `webapp_grl_tsp.env.example` lists them
with their defaults. Only `MDB_API_BASE_URL` is required: the root under which
`/api/v1/metadata` and `/api/v2/measurements/daily` live (production
`http://<data02-host>/mdb`).

A missing or invalid value stops the app at start with one log line,
`Configuration error: <variable> ...`, naming every problem, and exit code 4. The production
command runs gunicorn (2 workers x 4 threads, `--worker-class gthread`; the app is I/O-bound,
so threads keep page loads and the healthcheck responsive during slow Loads) with `--preload`, so this happens before any worker starts: the
container stops and never becomes healthy (`docker compose up --wait` fails with the reason
in the log), and no broken page is ever served.

## Development

The dev stack runs the Dockerfile's `dev` stage (IPython, ipdb, gunicorn `--reload`, one
worker, `--timeout 0`) with `./app` mounted over `/app`, against the monitoring_db dev API on
the workstation (`http://localhost:8099`, started from the monitoring_db repository, see its
`docs/development_workflow.md`). No secrets are needed.

```bash
docker compose -f compose.develop.yml up -d --build    # http://localhost:8052/app/tsp/
docker compose -f compose.develop.yml logs -f
docker compose -f compose.develop.yml down
```

- Code reload: saving a `.py` file in `app/` restarts the worker (gunicorn polls the files;
  works on bind mounts from Windows). No rebuild needed.
- Rebuild (`--build`) after a change to `app/requirements*.txt` or the Dockerfile.
- The container reaches the dev API as `host.docker.internal:8099`
  (`MDB_API_BASE_URL=http://host.docker.internal:8099`, `extra_hosts` host-gateway).
- ipdb: put `import ipdb; ipdb.set_trace()` in the code, trigger it in the browser, then
  `docker attach webapp-grl-tsp-dev`. Detach with Ctrl-P Ctrl-Q; Ctrl-C would stop the
  container.

## Tests

```bash
docker build -t webapp_grl_tsp:local .
bash tests/run.sh webapp_grl_tsp:local                          # full suite (what the release build runs)
bash tests/run.sh --quick webapp_grl_tsp:local                  # unit + image checks, no app start
TEST_FILTER='^unit:' bash tests/run.sh webapp_grl_tsp:local     # only the unit tests
APP_SRC=app bash tests/run.sh webapp_grl_tsp:local              # test the checkout's app/ without rebuilding
```

Runs from Git Bash on Windows (Docker Desktop), WSL and Linux. No secrets, no network: the
containers run with `--network none` or on a private `--internal` network.

- **Unit** (`tests/unit/test_*.py`, stdlib `unittest`): all in one container of the image,
  as the app user, `--network none`. A test's name is `unit: <module>: <docstring>`. The
  client and page tests run the fake API (`tests/fake_api.py`) in a thread and drive the
  page through its callbacks like a browser (`tests/dash_page.py`, the Flask test client):
  they check what the user sees and which API requests are made, not how the code is split.
- **Image**: user `tsp` (uid/gid 30001), gunicorn (2 gthread workers x 4 threads) without `--reload`, HEALTHCHECK on
  `/app/tsp/`, `pip check`, packages and the app import, no IPython/ipdb in the release
  image, and the Dockerfile's `ARG PYTHON_IMAGE` equals `TSP_PYTHON_IMAGE` (by digest) with
  `prod` as the last stage.
- **Smoke** (skipped by `--quick`): the fake API in its own container and the image with its
  own command on a private `--internal` network; the app becomes healthy (polled, no fixed
  sleep), `GET /app/tsp/` returns the Dash page with local stylesheets, a Load of
  QAA2017-03 gives the trumpet with `ALT: 1.97 m` and the slider another year, a raw-mode
  Load (Daily switch off) gives time series traces and a resolution label, 3 concurrent slow
  Loads leave `GET /app/tsp/` fast, gunicorn is
  PID 1 as uid 30001, no traceback in the log; without `MDB_API_BASE_URL` the container
  stops with the one-line configuration error.

Output: one `PASS:`/`FAIL:` line per test, then `ALL <n> TESTS PASSED` (exit 0) or
`<m> OF <n> TESTS FAILED` (exit 1); usage errors exit 2. See the header of `tests/run.sh`.

Measured on the workstation (Docker Desktop), 2026-11-10, from Git Bash: `--quick` 64 tests
in 13-14 s (the unit layer, 56 tests, about 9 s including the container start; the image
check container runs at the same time) and the full run 70 tests in 26-33 s. Targets:
`--quick` under 15 s, full run under 60 s.

## Third-party files

- `app/assets/bootstrap.min.css`: Bootstrap **5.3.8**, unchanged, from
  `https://cdn.jsdelivr.net/npm/bootstrap@5.3.8/dist/css/bootstrap.min.css` (downloaded
  2026-11-10, 232111 bytes, MIT licence in its header). Integrity
  `sha384-sRIl4kxILFvY47J16cr9ZwB07vP4J8+LH7qKQnuqkuIAvNWLzeN8tE5YBujZqJLB` (the SRI
  published by getbootstrap.com for 5.3.8), sha256
  `d85327d99c7a3ee1f9b5d0500d1370acea3ad2db39c163c2f51f232baedbdede` (equal to jsDelivr's
  package listing). `.gitattributes` keeps it byte-identical (`-text`). Served by the app
  itself, so the page needs no CDN. To update: download the new version, check its hash
  against the published SRI, replace the file and update this paragraph and `style.css`'s
  header. dash-bootstrap-components 2.0 supports Bootstrap 5.3.
- plotly.js and the Dash renderer come from the installed Python packages (`serve_locally`).

## Release

Releases are built from a tag on `develop/main` (year-based: `2026.1`, `2026.2`, ...) by
`scripts/build_image.sh` in dtu_sus_web_server:

```bash
scripts/build_image.sh webapp_grl_tsp https://github.com/tingeman/webapp_grl_tsp.git 2026.1
```

It builds the committed content of the tag with a plain `docker build` (no target, no build
args: the last stage, `prod`, ships), refuses tracked `secrets/`, `*.vault` and `*.env` files
(`compose.pins.env` is allowed), then runs `bash tests/run.sh <image>`. No bundle is written
unless the tests pass. Deployment: `dtu_sus_web_server`, `ansible/vars/releases.yml` and
`ansible/playbook_install_webapp_grl_tsp.yml`.

## Dependencies (lock files)

- Direct dependencies: `app/requirements.in` (production) and `app/requirements-dev.in`
  (ipython, ipdb, matplotlib-inline; only in the `dev` stage, compiled with
  `requirements.txt` as constraint, so it never changes a production version).
- Locks: `app/requirements.txt` and `app/requirements-dev.txt`, every transitive package with
  hashes. The Dockerfile installs them with `pip install --require-hashes`.
- Compile after editing an `.in` file (needs Docker and Python 3.8+; uv runs in a container
  of the pinned Python image from `compose.pins.env`):

```bash
python scripts/compile_lock.py                    # keep the locked versions, add/remove what changed
python scripts/compile_lock.py --package dash     # upgrade one package (repeatable)
python scripts/compile_lock.py --upgrade --exclude-newer 2026-11-03   # upgrade all, with a cooldown
```

- The first lock was compiled with `--exclude-newer 2026-11-03` (a one-week cooldown).
- Base image: `ARG PYTHON_IMAGE` in the Dockerfile and `TSP_PYTHON_IMAGE` in
  `compose.pins.env` hold the same `python:<version>-slim@sha256:<digest>` (a test checks
  it), the same image as webapp_nuki. To update, change both
  (`docker buildx imagetools inspect python:3.13-slim`), recompile the locks and rebuild.
