# webapp_grl_tsp

Thermal state of permafrost (TSP) in Greenland: a Dash app that plots borehole ground
temperatures (daily time series and trumpet curves per hydrological year) from the
monitoring_db read API. Served at `/app/tsp/` on arctic.sustain.dtu.dk, deployed from
`dtu_sus_web_server` (`ansible/playbook_install_webapp_grl_tsp.yml`).

Work in progress: see `dtu_sus_web_server/docs/plan/PLAN_tsp-app.md`. The current state is
the skeleton (placeholder page, settings, release tooling, tests).

## Layout

| Path | What |
|---|---|
| `app/` | The app. Modules are imported as top-level modules, working directory `/app`; gunicorn runs `app:server`. |
| `app/config.py` | Settings from environment variables (documented in `webapp_grl_tsp.env.example`). |
| `app/trumpet.py` | Pure computation (numpy, no Dash): daily API payloads to time-series arrays and per-year trumpet statistics (pypf method). Interface in its module docstring. |
| `app/requirements.in`, `app/requirements-dev.in` | Direct dependencies (production, dev tools). |
| `app/requirements.txt`, `app/requirements-dev.txt` | Hash locks, written by `scripts/compile_lock.py`. |
| `Dockerfile` | Stages `runtime`, `dev`, `prod` (prod last: what a release ships). |
| `compose.pins.env` | Base image digest (`TSP_PYTHON_IMAGE`) and uv version (`TSP_UV_VERSION`). |
| `compose.develop.yml` | Development stack (dev stage, `./app` mounted, auto-reload). |
| `tests/run.sh` | The test suite: unit, image and smoke layers. Run by the release build. |
| `tests/fixtures/` | Recorded API payloads for the tests, `record.py` to re-record them; provenance in its README. |

## Settings

All settings come from the container environment; `webapp_grl_tsp.env.example` lists them
with their defaults. Only `MDB_API_BASE_URL` is required: the root under which
`/api/v1/metadata` and `/api/v2/measurements/daily` live (production
`http://<data02-host>/mdb`).

A missing or invalid value stops the app at start with one log line,
`Configuration error: <variable> ...`, naming every problem, and exit code 4. The production
command runs gunicorn with `--preload`, so this happens before any worker starts: the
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
  as the app user, `--network none`. A test's name is `unit: <module>: <docstring>`.
- **Image**: user `tsp` (uid/gid 30001), gunicorn without `--reload`, HEALTHCHECK on
  `/app/tsp/`, `pip check`, packages and the app import, no IPython/ipdb in the release
  image, and the Dockerfile's `ARG PYTHON_IMAGE` equals `TSP_PYTHON_IMAGE` (by digest) with
  `prod` as the last stage.
- **Smoke** (skipped by `--quick`): the image with its own command becomes healthy (polled,
  no fixed sleep), `GET /app/tsp/` returns the Dash page, gunicorn is PID 1 as uid 30001,
  no traceback in the log; without `MDB_API_BASE_URL` the container stops with the one-line
  configuration error.

Output: one `PASS:`/`FAIL:` line per test, then `ALL <n> TESTS PASSED` (exit 0) or
`<m> OF <n> TESTS FAILED` (exit 1); usage errors exit 2. See the header of `tests/run.sh`.

Measured on the workstation (Docker Desktop), 2026-11-10, from Git Bash: `--quick` 42 tests
in 11 s (the unit layer alone, 34 tests, 5 s including the container start) and the full run
47 tests in 20 s. Targets: `--quick` under 15 s, full run under 60 s.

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
