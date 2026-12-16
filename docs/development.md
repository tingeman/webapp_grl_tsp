# Developer guide

How the repository is laid out, which setting goes where, and how to run and test the apps
locally. What the apps show and how releases are built: [README](../README.md). Planned
work: [roadmap](roadmap.md).

## Repository layout

| Path | What |
|---|---|
| `apps/nuki/` | The nuki app, import root of its process (`gunicorn app:server` runs there): `app.py` (Flask server, builds the one API client, mounts the pages), `config.py` (nuki's own settings and defaults, `client_args`), `tabpage.py` (nuki's `PageConfig` for the shared tab page at `/app/nuki/v3/`, under construction), `v2/` (the page at `/app/nuki/`: layout, callbacks, texts, redirects from the old `/app/nuki/v2/` URLs, `v0p1_review/`). |
| `apps/tsp/` | The tsp app, import root of its process: `app.py` (one Flask server, both pages), `config.py`, `tabpage.py` (tsp's `PageConfig`: the tab page at `/app/tsp/`), `stations.py` (the borehole rules, from the v1 metadata), `texts.py` (the tab page's texts and those both pages show), `v1/` (the previous page at `/app/tsp/v1/`, with its own API client and `assets/`; deleted when v1 is retired, nothing outside it imports it except `app.py`). |
| `core/` | Code shared by the apps, imported as `core.<module>` (`/app` is on `PYTHONPATH`): `settings.py` (the settings loader and the shared variables), `trumpet.py`, `mdb/` (the monitoring_db API client, `api_client.py`: all data access of nuki and of tsp's tab page; raw series, join, profile, download, figures, controls, texts), `tabpage/` (the tab page: `create_app(server, client, PageConfig)`, `plots/`, `cards/`, `tabs.py`, `query.py`, `links.py`), `assets/` (Bootstrap, `style.css`, `profile.js`, `stationmap.js`, vendored Leaflet/proj4). |
| `tests/` | `run.sh` (entry point, all apps and the image); `nuki/`, `tsp/` (each `unit/`, `fake_api.py`, `fixtures/`, `smoke_check.py`); `core/unit/`. |
| `scripts/` | `start.sh` (the image's command: `APP`, gunicorn settings per app, `--dev`, `--check-api`), `compile_lock.py` (the lock files). |
| `requirements/` | `requirements.in`, `requirements-dev.in` and their hash locks (one set for the image). |
| `Dockerfile` | Stages `runtime`, `dev`, `prod`; `prod` must stay last (releases run a plain `docker build`). |
| `compose.develop.yml`, `compose.develop.prodapi.yml` | The local dev stack for both apps, and its override for the production API. |
| `compose.pins.env` | Base image digest and uv version (no secrets). |
| `.devcontainer/` | VS Code dev container (the `dev` stage with a shell). |
| `webapp_nuki.env.example`, `webapp_grl_tsp.env.example` | Templates of the env files: every variable with its default. |
| `nginx/` | Optional dev nginx for nuki (compose profile `nginx`). |
| `docs/` | This guide, `roadmap.md`, `plan/` (open plans), `archive/` (finished plans, tsp's old repository docs). |
| `secrets/` | **Gitignored, local only**: the dev env files and `nginx/` certificates. Never committed. |

## Settings

Both apps read their settings **only from environment variables**; no file is read by the
code. The loader is `core/settings.py` (the shared variables, the parsers, the list of removed
names); each app's `config.py` adds its own variables and defaults and maps them to the API
client (`client_args`). `APP` (`nuki` or `tsp`, no default) selects the app and is set by
compose, not in the env files.

| Variable | Apps | Default | Notes |
|---|---|---|---|
| `MDB_API_BASE_URL` | both | **required** | The monitoring_db API root, e.g. `http://<data02-host>/mdb` (the apps call `<root>/api/v1/...` and `<root>/api/v2/...`); a trailing `/api/v1` or `/api/v2` is stripped. |
| `MDB_API_TOKEN` | both | empty: no header | Secret. Sent as `Authorization: Bearer <token>`. |
| `MDB_API_TIMEOUT_S` | both | 30 | Timeout of one request, seconds. |
| `MDB_API_MAX_RETRIES` | both | 2 | Retries of connection errors only (tsp's v1 page never retries). |
| `MDB_API_BACKOFF_S` | both | 0.5 | Backoff factor of those retries, seconds. |
| `MDB_API_MAX_PARALLEL` | both | nuki 2, tsp 4 | Most requests in flight at once per data call (the API has 4 workers for all apps). |
| `MDB_API_DAILY_CHUNK_YEARS` | both | 3 | Hydrological years per `/daily` request. |
| `MDB_API_RAW_CHUNK_YEARS` | both | 1 | Years per `/raw` request. |
| `DATAFORSYNINGEN_TOKEN` | both | empty: no map | The station map's token (part of the page, but kept out of git). |
| `LOG_LEVEL` | both | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR`. |
| `NUKI_STATION_PATTERN` | nuki | `^NUKI-SIS-M[0-9]+$` | Stations whose identifier fully matches are shown. |
| `NUKI_DOWNLOAD_TIME_BUDGET_S` | nuki | 75 | Seconds a download may spend starting API requests. |
| `TSP_DEFAULT_YEARS` | tsp | 10 | Default load range: the last N hydrological years. |
| `TSP_EARLIEST` | tsp | `1960-08-01` | Start of "Full record" and of the date picker. |

The templates explain each variable. An empty value counts as not set. A missing or invalid
value stops the app at start with one log line `Configuration error: ...` naming every
problem (exit code 3; the container never becomes healthy). Unknown variables (e.g. a stale
`INFLUXDB_*`) are ignored.

**Removed names are an error**, so a forgotten env file stops the app with the reason
instead of starting with defaults (the table `REMOVED` in `core/settings.py`):

| Removed | Use instead |
|---|---|
| `BACKEND_API_BASE_URL` | `MDB_API_BASE_URL` (the root, without `/api/v1`) |
| `BACKEND_API_TIMEOUT_SECONDS` | `MDB_API_TIMEOUT_S` |
| `BACKEND_API_MAX_RETRIES` | `MDB_API_MAX_RETRIES` |
| `BACKEND_API_BACKOFF_FACTOR` | `MDB_API_BACKOFF_S` |
| `BACKEND_API_MAX_PARALLEL` | `MDB_API_MAX_PARALLEL` |
| `BACKEND_API_RAW_CHUNK_YEARS` | `MDB_API_RAW_CHUNK_YEARS` |
| `BACKEND_API_DAILY_CHUNK_YEARS` | `MDB_API_DAILY_CHUNK_YEARS` |
| `DOWNLOAD_TIME_BUDGET_S` | `NUKI_DOWNLOAD_TIME_BUDGET_S` |
| `MDB_API_CHUNK_YEARS` (tsp) | `MDB_API_DAILY_CHUNK_YEARS` |
| `DEBUG` | `LOG_LEVEL=DEBUG` |
| `APP_ENV` | nothing: no env file is read; pass the settings in the container environment |

**Secrets** (`MDB_API_TOKEN`, `DATAFORSYNINGEN_TOKEN`) never appear in error messages, in
`repr` or in logs. A new variable goes into the app's template (or both, if shared), with a
safe default in `core/settings.py` (shared) or the app's `config.py`.

### Where the values come from

**Development.** One env file per app in `secrets/` (gitignored), copied from the template
and filled in:

| App | Template | Dev env file |
|---|---|---|
| nuki | `webapp_nuki.env.example` | `secrets/webapp_nuki.dev.env` |
| tsp | `webapp_grl_tsp.env.example` | `secrets/webapp_grl_tsp.dev.env` |

- `compose.develop.yml` passes them to the containers with `env_file:` (required). **Both
  files must exist** before `docker compose -f compose.develop.yml ...` runs at all, even to
  start one service: compose checks every service's `env_file`.
- A variable under `environment:` in a compose file wins over the same one in the env file.
  `compose.develop.yml` sets only `APP` and dev values there; the override
  `compose.develop.prodapi.yml` sets `MDB_API_BASE_URL` (see below).
- After editing an env file: `docker compose -f compose.develop.yml up -d <service>` (recreates
  the container). `restart` does not reread the file.
- The dev container (`.devcontainer/compose.devcon.yml`) uses nuki's file the same way. For
  tsp, change `APP` to `tsp` and the `env_file` path to `../secrets/webapp_grl_tsp.dev.env`
  there (the path is relative to `.devcontainer/`).

**Production.** dtu_sus_web_server deploys the apps on `sus-parcweb01`; its compose files pass
`secrets/webapp_nuki.env` and `secrets/webapp_grl_tsp.env` from its vault with `env_file:`
(the same variable names; as find_artek). This repository holds no production configuration.

## Running the apps locally

### Backend

The apps need a monitoring_db API. Two options:

1. **The local monitoring_db dev stack** (repository `dtu_sus_monitoring_db`; start, stop and
   restore a production dump as described in its README and `CLAUDE.md`). Its API is on host
   port 8099; in both dev env files set `MDB_API_BASE_URL=http://host.docker.internal:8099`.
   Backend URLs: admin <http://localhost:8099/admin/> (port 8099 has no landing page), admin
   via its nginx <http://localhost:8081/mdb/admin/> (prefix `/mdb/`), Adminer
   <http://localhost:8080>.
2. **The production API, read only, over the DTU VPN**: add the override
   `compose.develop.prodapi.yml`, which sets `MDB_API_BASE_URL=http://192.38.87.126/mdb` for
   both apps (the IP address: the host name gets 400 from Django's `ALLOWED_HOSTS`). The env
   files keep the rest. The production API is shared by the live apps (4 workers): browse as a
   user would, and avoid repeated Full-mode loads of long periods and large downloads. When
   monitoring_db requires API tokens (roadmap R27), `MDB_API_TOKEN` must be valid there.

### The dev stack

`compose.develop.yml` (project `webapp_dev`) builds the Dockerfile's `dev` stage once (image
`webapp_grl_tsp:dev`: IPython, ipdb, gunicorn `--reload`, one worker, `--timeout 0`) and runs
one service per app. `./apps` and `./core` are mounted over `/app/apps` and `/app/core`, so
saving a `.py` file reloads the app; rebuild (`--build`) after a change to `requirements/*.txt`
or the `Dockerfile`.

| Service | Container | `APP` | URLs |
|---|---|---|---|
| `webapp_nuki` | `webapp-nuki` | `nuki` | <http://localhost:8050/app/nuki/>, <http://localhost:8050/app/nuki/v3/> |
| `webapp_grl_tsp` | `webapp-grl-tsp-dev` | `tsp` | <http://localhost:8052/app/tsp/>, <http://localhost:8052/app/tsp/v1/> |

```bash
docker compose -f compose.develop.yml up -d --build                     # both apps
docker compose -f compose.develop.yml up -d --build webapp_nuki         # one app (or webapp_grl_tsp)
docker compose -f compose.develop.yml -f compose.develop.prodapi.yml up -d --build   # against the production API
docker compose -f compose.develop.yml logs -f webapp_grl_tsp
docker compose -f compose.develop.yml up -d webapp_nuki                 # after editing its env file
docker compose -f compose.develop.yml stop                              # stop, keep the containers
docker compose -f compose.develop.yml down                              # remove (either variant); back to the local backend: up without the override
```

- **ipdb:** put `import ipdb; ipdb.set_trace()` in the code, trigger it in the browser, then
  `docker attach webapp-nuki` (or `webapp-grl-tsp-dev`). Detach with Ctrl-P Ctrl-Q; Ctrl-C would
  stop the container.
- **nginx (optional, nuki only, ports 80/443):** `nginx_nuki` is in the compose profile
  `nginx` and needs the certificates in `secrets/nginx/`:
  `docker compose -f compose.develop.yml up -d --build nginx_nuki webapp_nuki`.
- **Dev container (VS Code "Reopen in Container"):** opens the checkout at `/workspace` in the
  `dev` image, `apps/` and `core/` also mounted over `/app/apps` and `/app/core`. Start the app
  inside with `/app/start.sh --dev`: <http://localhost:8040/app/nuki/>.

## Tests

Tests run in Docker; no local Python environment is needed. From the repository root (Git
Bash on Windows):

```bash
docker build -t webapp_grl_tsp:local .
bash tests/run.sh webapp_grl_tsp:local                                  # full suite (both apps), what the release build runs
APP_SRC=. TEST_FILTER=':unit:' bash tests/run.sh webapp_grl_tsp:local   # all unit tests on the checkout, no rebuild
TEST_FILTER='^nuki:' bash tests/run.sh webapp_grl_tsp:local             # one app (also ^tsp:, ^core:, image)
bash tests/run.sh --quick webapp_grl_tsp:local                          # skip the smoke tests
```

- Test names start with `nuki:`, `tsp:`, `core:` or `image:`; `TEST_FILTER` is an extended
  regular expression matched against them. Output: one `PASS:`/`FAIL:` line per test, then
  `ALL <n> TESTS PASSED` (exit 0) or `<m> OF <n> TESTS FAILED` (exit 1). Details in the header
  of `tests/run.sh`.
- `APP_SRC=.` copies the checkout's `apps/` and `core/` into the test containers. Rebuild the
  image after a change to `requirements/`, `scripts/start.sh` or the `Dockerfile`.
- The tests use stubs of the API (`tests/<app>/fake_api.py`, `tests/<app>/fixtures/`) and
  dummy settings passed with `-e`: no secrets, no network.
- Shell scripts: `bash -n <script>`; they keep LF line endings (`.gitattributes`).
- Ruff, mypy and pytest are not set up.

## Dependencies (lock files)

Direct dependencies are in `requirements/requirements.in` (production) and
`requirements/requirements-dev.in` (the `dev` stage only, compiled with `requirements.txt` as
constraint). The locks `requirements/requirements.txt` and `requirements-dev.txt` hold every
package with hashes (`pip install --require-hashes`); never edit them by hand. Regenerate them
after editing an `.in` file (needs Docker; uv runs in a container of the pinned Python image):

```bash
python scripts/compile_lock.py                    # keep the locked versions, add/remove what changed
python scripts/compile_lock.py --package dash     # upgrade one package (repeatable)
python scripts/compile_lock.py --upgrade --exclude-newer 2026-11-01   # upgrade all, with a cooldown
```

The base image digest is in two places, `ARG PYTHON_IMAGE` in the `Dockerfile` and
`WEBAPP_PYTHON_IMAGE` in `compose.pins.env` (a test checks they match): change both together
(`docker buildx imagetools inspect python:3.13-slim`), then recompile the locks.

## Git in the shared workspace

The apps are developed together with `dtu_sus_monitoring_db` (the API) and
`dtu_sus_web_server` (the deployment). Treat each repository on its own: branch, check the
status and commit in each separately, and keep the commit messages of one cross-repo change
aligned. Branches and commit rules of this repository: `CLAUDE.md`, section "Git".

The former `CROSS_REPO_DEV_README.md` (setup notes and change log since 2026-06) is in the git
history.
