# Plan: one settings scheme and one folder layout for both apps

Status: **approved (2026-12-16)**. Roadmap: R31 (new), the env-name part of R20, R27, R26 (a) and (b). Branch: `agent-settings-layout` (from `agent-station-map`; released together with PLAN_tsp-tabs and PLAN_station-map).

## Goal

1. Both apps read their settings **only from environment variables**, through one loader in `core/settings.py`. No env file is read by the code, no `APP_ENV`, no `DEBUG`, no `/app/secrets` in the image.
2. **One set of variable names**: `MDB_API_*` for the API (both apps), `NUKI_*` / `TSP_*` for what only one app has, `DATAFORSYNINGEN_TOKEN`, `LOG_LEVEL`.
3. Env files reach the containers with compose **`env_file:`**, in dev (`secrets/<app>.dev.env`) and in production (`secrets/<app>.env` from the vault), as tsp, find_artek and webapp_usage_stats already do on sus-parcweb01.
4. **One folder for local secrets** (`secrets/`); the leftover `app/`, `apps/nuki/secrets/` and the second nuki dev file (`webapp_nuki.dev-prodapi.env`) are no longer needed.
5. **The same code layout for both apps** (`app.py`, `config.py`, `tabpage.py`, the old page as a package).
6. The apps send the monitoring_db API token when `MDB_API_TOKEN` is set (R27).
7. One developer guide, `docs/development.md`.

## Current state

- nuki: `apps/nuki/config.py` loads `apps/nuki/secrets/.env.$APP_ENV` with python-dotenv (`override=True`: the file beats the container environment), then pydantic-settings. `DEBUG` is required. Names `BACKEND_API_*` (URL ending in `/api/v1`), `DOWNLOAD_TIME_BUDGET_S`, `NUKI_STATION_PATTERN`, `DATAFORSYNINGEN_TOKEN`. Production mounts `secrets/webapp_nuki.env` at `/app/secrets/.env.production` (dtu_sus_web_server `docker/compose_webapp_nuki.yml`); the image links `apps/nuki/secrets` to `/app/secrets` (`Dockerfile`, end of the runtime stage).
- tsp: `apps/tsp/config.py` reads `os.environ` (`MDB_API_*`, `TSP_*`, `DATAFORSYNINGEN_TOKEN`) and stops with one line naming every bad value. Production: `env_file: ./secrets/webapp_grl_tsp.env`.
- Both build the shared client through `config.client_args` (`core/mdb/api_client.py`); tsp's v1 page has its own client (`apps/tsp/api_client.py`).
- Dev: `compose.develop.yml` mounts nuki's file (Docker creates `apps/nuki/secrets/` in the checkout); `compose.develop.prodapi.yml` needs a second nuki file because of `override=True`; `.devcontainer/compose.devcon.yml` mounts it too. `tests/run.sh` mounts a dummy nuki file at `/app/secrets/.env.production`.
- Leftovers: `app/` (untracked, only an old mount point), `scripts/webapp_nuki.dev.env` (untracked, gitignored), `compose.prod.yml` (stale, R26 a), `CROSS_REPO_DEV_README.md` beside the README's dev section.
- Layout: nuki `apps/nuki/{app.py, config.py, v2/, v3/__init__.py}`; tsp `apps/tsp/{app.py, config.py, tabs_page.py}` plus v1's flat modules (`layout.py`, `callbacks.py`, `figures.py`, `api_client.py`, `rawseries.py`, `texts.py`, `assets/`).
- find_artek (for comparison): plain `os.getenv`, `env_file: .dev.env` in dev, `env_file: ./secrets/webapp_find_artek.env` in production, `ENVIRONMENT_SETUP.md` lists every variable.

## Design notes

### Settings

`core/settings.py` (from tsp's `config.py`): a table `VARIABLE -> (field, parser, default)`; `load(fields, environ=None)` returns a frozen dataclass or raises `ConfigError` naming every problem; values of secret variables (`MDB_API_TOKEN`, `DATAFORSYNINGEN_TOKEN`) never appear in messages, `repr` or logs. Shared fields are declared once in core; each app's `config.py` adds its own and its defaults, and keeps `client_args(settings)`.

| Variable | Apps | Default | Was |
|---|---|---|---|
| `MDB_API_BASE_URL` | both, **required** | | nuki `BACKEND_API_BASE_URL` (ended in `/api/v1`; a trailing `/api/v1` or `/api/v2` is still accepted and stripped) |
| `MDB_API_TOKEN` | both, secret | none (no header) | new (R27) |
| `MDB_API_TIMEOUT_S` | both | 30 | nuki `BACKEND_API_TIMEOUT_SECONDS` |
| `MDB_API_MAX_RETRIES` | both | 2 | nuki `BACKEND_API_MAX_RETRIES` |
| `MDB_API_BACKOFF_S` | both | 0.5 | nuki `BACKEND_API_BACKOFF_FACTOR` (tsp had none) |
| `MDB_API_MAX_PARALLEL` | both | nuki 2, tsp 4 (unchanged) | nuki `BACKEND_API_MAX_PARALLEL` |
| `MDB_API_DAILY_CHUNK_YEARS` | both | 3 | nuki `BACKEND_API_DAILY_CHUNK_YEARS`, tsp `MDB_API_CHUNK_YEARS` |
| `MDB_API_RAW_CHUNK_YEARS` | both | 1 | nuki `BACKEND_API_RAW_CHUNK_YEARS` |
| `DATAFORSYNINGEN_TOKEN` | both, secret | "" (no map) | unchanged |
| `LOG_LEVEL` | both | INFO | nuki `DEBUG=True` meant DEBUG |
| `NUKI_STATION_PATTERN` | nuki | `^NUKI-SIS-M[0-9]+$` | unchanged |
| `NUKI_DOWNLOAD_TIME_BUDGET_S` | nuki | 75 | `DOWNLOAD_TIME_BUDGET_S` |
| `TSP_DEFAULT_YEARS`, `TSP_EARLIEST` | tsp | 10, 1960-08-01 | unchanged |

`APP` stays (it picks the app). `APP_ENV` and `DEBUG` go. **An old name in the environment is an error**, not ignored: `BACKEND_API_BASE_URL is no longer read: use MDB_API_BASE_URL (the root, without /api/v1)`. A deployment that forgets to update the env file then stops at once with the reason in the log, instead of starting with defaults. (`INFLUXDB_*` and other unknown names stay ignored.)

nuki on a configuration error: `app.py` logs the one line and exits with gunicorn's boot-error code (3), so the master stops and the container never becomes healthy, as tsp does with `--preload`. No `--preload` for nuki (its client and pages would be created before the fork).

### Files

```
secrets/                      gitignored, the only folder with secrets (local)
  webapp_nuki.dev.env         template webapp_nuki.env.example
  webapp_grl_tsp.dev.env      template webapp_grl_tsp.env.example
  nginx/                      dev certificates
webapp_nuki.env.example       templates, named like the production files
webapp_grl_tsp.env.example    (dtu_sus_web_server: docker/secrets/webapp_nuki.env, webapp_grl_tsp.env)
```

`compose.develop.yml`: both apps `env_file: secrets/<app>.dev.env` (required for nuki and tsp: without it the app has no URL; the error message says which file to create), `environment:` sets only `APP` and dev values; the prodapi override sets `MDB_API_BASE_URL` for both (environment beats `env_file`). The dev container uses nuki's file the same way.

### Code layout (T4)

```
apps/<app>/
  app.py        Flask server, mounts the pages, builds the one API client
  config.py     the app's own variables and defaults, client_args (on core/settings.py)
  tabpage.py    the PageConfig for core/tabpage   (nuki: from v3/__init__.py; tsp: from tabs_page.py)
  v2/ | v1/     the previous page as a package, deleted when retired
core/           everything shared (settings, mdb, tabpage, assets)
```

nuki's v3 page keeps its URL `/app/nuki/v3/`; only the module moves.

### Effect on the API

None: the same requests, ranges and parallelism (defaults kept per app). With `MDB_API_TOKEN` set, each request carries `Authorization: Bearer ...`; no extra requests.

### Deployment impact (dtu_sus_web_server, in one change with this release)

- `docker/compose_webapp_nuki.yml`: replace the volume `./secrets/webapp_nuki.env:/app/secrets/.env.production:ro` with `env_file: - ./secrets/webapp_nuki.env`; drop `APP_ENV=production`.
- Vault `webapp_nuki.env`: the new names (table above), `MDB_API_BASE_URL` in the root form (closes their W12), drop `DEBUG` and the `INFLUXDB_*` lines (W9b); `.perms` can become `0400` root like the others (compose reads it as root).
- Vault `webapp_grl_tsp.env`: `MDB_API_CHUNK_YEARS` → `MDB_API_DAILY_CHUNK_YEARS` if set.
- Both: `DATAFORSYNINGEN_TOKEN` (from PLAN_station-map); later `MDB_API_TOKEN` (R27).
- `playbook_install_webapp_nuki.yml`: the forced recreate (needed for the bind-mounted file) and the `-u 30000` on the post-check are no longer needed; `start.sh --check-api` keeps its interface.
- Their `.claude/skills/service-playbook/SKILL.md` describes secrets as mounted files; most of their services use `env_file:`. Worth correcting there.
- Rollback: an older image needs the older compose file and env file (both in their git history and vault history).

## Assumptions

- Old names are an error (see above), not read as a fallback: the env files change in the same deploy as the image, so a fallback would only hide a forgotten file.
- Production env file names stay `webapp_nuki.env` and `webapp_grl_tsp.env` (no change in the vault's file list).
- `pydantic`, `pydantic-settings` and `python-dotenv` leave `requirements.in` if nothing else imports them (the lock is regenerated; a pinned transitive version may stay if Dash needs it).
- The image keeps `/app/logs`; only `/app/secrets` and the link go.
- `nginx/` (the optional dev nginx for nuki) stays where it is.
- tsp v1 keeps its own client until v1 is retired; it gets the token header too (T2).

## Tasks

### T1. `core/settings.py` and both apps on it
- Files: new `core/settings.py`; `apps/nuki/config.py`, `apps/nuki/app.py` (LOG_LEVEL, config error exit), `apps/tsp/config.py`, `apps/tsp/app.py`, `apps/tsp/api_client.py` and v1 modules (field renames), `apps/nuki/v2/callbacks.py`, `apps/nuki/v3/__init__.py`, `apps/tsp/tabs_page.py`, `core/mdb/api_client.py` (`base_url_name` texts), `scripts/start.sh` (`--check-api` for both from the new settings; same interface), `tests/run.sh` (nuki gets `-e` variables, no dummy file), `tests/nuki/unit/support.py`, `tests/*/unit/test_config.py` (new `tests/core/unit/test_settings.py`), every test that names an old variable or field.
- Acceptance: both apps start from the environment only; an old name or a missing `MDB_API_BASE_URL` stops the app with one line naming the variable and never a secret value; the table's defaults hold; `--check-api` output unchanged in form.
- Validation: full `tests/run.sh` on a rebuilt image.
- Agent: implementer.
- Deployment impact: the variable names (above).

### T2. API token (R27)
- Files: `core/mdb/api_client.py` (session header), `apps/tsp/api_client.py` (v1), both fake APIs (accept with and without), tests.
- Acceptance: header sent when `MDB_API_TOKEN` is set, absent when not; a `401`/`403` gives the normal API error; the token never appears in logs, errors or `repr`.
- Validation: unit tests, then full suite.
- Agent: implementer.
- Deployment impact: optional `MDB_API_TOKEN` in both vault files.

### T3. Image, compose and dev setup (Dockerfile and compose changes, flagged here)
- Files: `Dockerfile` (drop `/app/secrets`, its chmod and the link; comments), `.dockerignore` (keep excluding `secrets`, `*.env`), `compose.develop.yml` (`env_file:` for both, header comment), `compose.develop.prodapi.yml` (only `MDB_API_BASE_URL`), `.devcontainer/compose.devcon.yml`, delete `compose.prod.yml` (R26 a), both `*.env.example` (new names, grouped shared / app), `requirements/requirements.in` and the locks (`scripts/compile_lock.py`), image tests in `tests/run.sh` (no `/app/secrets`, no link).
- Acceptance: `docker compose -f compose.develop.yml config -q` (with and without the override) passes; no mount point appears in the checkout; full suite passes.
- Validation: `docker build`, full `tests/run.sh`, `bash -n` on changed scripts.
- Agent: implementer.

### T4. Same code layout for both apps
- Files: `apps/nuki/v3/__init__.py` → `apps/nuki/tabpage.py`; `apps/tsp/tabs_page.py` → `apps/tsp/tabpage.py`; tsp's v1 modules and `assets/` → `apps/tsp/v1/`; imports in `app.py`, tests, `tests/run.sh` checks; R26 (b): stale paths in comments and docstrings.
- Acceptance: URLs unchanged (`/app/nuki/`, `/app/nuki/v3/`, `/app/tsp/`, `/app/tsp/v1/`); `git mv` so history follows; full suite passes.
- Validation: full `tests/run.sh`; dev apps answer 200 on all four URLs.
- Agent: implementer.

### T4b. tsp's tab page without v1 imports (added 2026-12-16, found in T4)
- After T4, `apps/tsp/tabpage.py` (the current page) imports `v1.api_client` (the station list rules `stations`, `ApiError`) and `v1.texts` (`TABS_*`, title, subtitle, footer). Retiring v1 would then break the current page.
- Files: new `apps/tsp/texts.py` (the tab page's texts and the title, subtitle, footer both pages show; v1 imports them from there), the station rules into `apps/tsp/tabpage.py` or `core.mdb` (using the shared client's metadata, no extra request), tests.
- Acceptance: nothing outside `apps/tsp/v1/` imports `v1`, except `app.py` mounting it; deleting `apps/tsp/v1/` and its mount would leave the tab page working; pages unchanged; same API requests.
- Validation: full `tests/run.sh`.
- Agent: implementer.

### T5. Docs
- Files: new `docs/development.md` (setup, the env files, the variable table, secrets rules; from `CROSS_REPO_DEV_README.md` and the README's dev section, which then link to it; `CROSS_REPO_DEV_README.md` removed or reduced to a link), `README.md` (layout), `CLAUDE.md` (layout, commands, env files), `.claude/agents/*.md` (paths), roadmap (R26 a/b, R27, R20 env part).
- Acceptance: one place describes how to run the apps and which variable goes where; no doc names `apps/nuki/secrets`, `APP_ENV` or `BACKEND_API_*` except as history.
- Agent: simple-task, then review by you (main session).

### T6. Local clean-up and dev check (you)
1. In your two dev env files, rename the variables (table above); `MDB_API_BASE_URL=http://host.docker.internal:8099` (no `/api/v1`); remove `DEBUG`; add `DATAFORSYNINGEN_TOKEN` if not there.
2. Delete `secrets/webapp_nuki.dev-prodapi.env`, `scripts/webapp_nuki.dev.env`, `app/`, and (after `docker compose -f compose.develop.yml down`) `apps/nuki/secrets/`.
3. `docker compose -f compose.develop.yml up -d --build`, then check `http://localhost:8050/app/nuki/`, `/app/nuki/v3/`, `http://localhost:8052/app/tsp/`, `/app/tsp/v1/`.
- Agent: you.

### T7. Release (you; together with PLAN_tsp-tabs and PLAN_station-map, after monitoring_db's location release)
1. Fast-forward `develop/main` to `agent-settings-layout` (my step, with your permission), tag.
2. dtu_sus_web_server: the changes under "Deployment impact", then `scripts/build_image.sh` and the deploy.
- Agent: you.

## Out of scope

- dtu_sus_web_server itself (listed above for you).
- The public tsp app (R21) and real per-app API tokens (created in monitoring_db's admin).
- Retiring nuki v2 or tsp v1.
- Moving `nginx/`.
