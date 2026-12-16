# webapp_grl_tsp (local folder webapp_nukissiorfiit)

This repository holds the **Dash web apps** that read the monitoring_db REST API, built as **one image**; the env variable `APP` picks the app a container runs (`scripts/start.sh`). Each app has its own container and URL prefix on the DTU SUS web server `sus-parcweb01` (`arctic.sustain.dtu.dk`):

- `nuki`: the Nukissiorfiit monitoring stations (ground temperatures, inclination, battery voltage), at `/app/nuki/` (public).
- `tsp`: the GRL TSP app (thermal state of permafrost: borehole time series and trumpet curves), at `/app/tsp/` (behind nginx basic auth): the tab page (`core/tabpage/`, Load button, links `?st=`/`?in=`/`?n=`), and the previous page at `/app/tsp/v1/`.

The apps read their data over HTTP from the monitoring_db API (`/mdb/api/v1`, `/v2`); they have no database access of their own. Until 2026-12 the tsp app was a repository of its own (`webapp_grl_tsp`, imported here with its history, tags `tsp-*`; `docs/archive/tsp/`), and this repository was called `webapp_nukissiorfiit` (image `webapp_nuki`).

Related repositories (read them when needed, but don't change them unless I ask):

- `C:\thin\02_Code\docker_projects\dtu_sus_web_server`: builds and deploys the apps on `sus-parcweb01`: `scripts/build_image.sh` (builds and tests the release image), playbook, compose file, nginx locations, `ansible/vars/releases.yml`, release procedure in `docs/deploy/releases.md`. Its `docs/plan/` and `docs/roadmap.md` hold cross-repo decisions about these apps (e.g. `PLAN_capacity-tuning.md`).
- `C:\thin\02_Code\docker_projects\dtu_sus_data02`: the host that runs monitoring_db, the API these apps read. They are not built or deployed there. data02 has its own copy of `scripts/build_image.sh`, used only for images deployed to data02: **never use it for these apps**.
- `dtu_sus_monitoring_db`: the backend API (`docs/read_api.md` documents v1 and v2).

Planned work is in `docs/roadmap.md`. Read it at the start of any non-trivial change.

## Code layout

The developer guide, `docs/development.md`, has the full layout, the settings table and the local setup.

- `apps/<app>/` is each app's import root (`gunicorn app:server` runs there; `/app` is on `PYTHONPATH` so `core` imports from both). One app runs per process. Both apps have the same files: `app.py` (entry point: the Flask server, the one API client, the mount of the Dash pages), `config.py` (the app's own variables and defaults on `core/settings.py`, `client_args`), `tabpage.py` (the app's `PageConfig` for the shared tab page), and the previous page as a package.
- nuki: `apps/nuki/v2/`: the page at `/app/nuki/` (layout, callbacks, texts, redirects from the old `/app/nuki/v2/` URLs; its API client and helpers are in `core/mdb/`). `apps/nuki/tabpage.py`: the tab page at `/app/nuki/v3/` (under construction; no Load button).
- tsp: `apps/tsp/tabpage.py`: the tab page at `/app/tsp/` (Load button); `stations.py` (borehole rules) and `texts.py` (the tab page's texts, title, footer) are shared by both pages. `apps/tsp/v1/`: the previous page at `/app/tsp/v1/` (`layout.py`, `callbacks.py`, `figures.py`, `api_client.py` (v1's own data access), `rawseries.py`, `texts.py`, `assets/`) until v1 is retired; nothing outside `v1/` imports it except `app.py`.
- `core/`: code shared by the apps, imported as `core.<module>`: `settings.py` (settings from environment variables only: the shared `MDB_API_*`, `DATAFORSYNINGEN_TOKEN`, `LOG_LEVEL`, the parsers, the removed names); `trumpet.py`; `mdb/` (`api_client.py`: **all** data access of nuki and of tsp's tab page (API v1 metadata and v2; keep API access in this module, callbacks don't call the API directly; the client takes plain arguments, each app maps its settings in `config.client_args`), raw series, join, download, profile, figures, control helpers, shared texts); `tabpage/` (the tab page: `create_app(server, client, PageConfig)`, `plots/` pure figure builders, `cards/` card components, `tabs.py` installation kind to cards, `query.py` and `links.py` the URL state and links); `assets/` (Bootstrap, `style.css`, `profile.js`, one copy for both pages). Sharing more is roadmap R20.
- `scripts/start.sh`: the image's command; reads `APP` (no default) and runs gunicorn with that app's settings. `--check-api` is the API check the deploy playbooks run (`docker exec <container> /app/start.sh --check-api`): keep its interface (exit code, `GET <url> -> <status>`), so the playbooks need no app paths.
- `tests/`: `run.sh` (entry point for all apps); `nuki/`, `tsp/` (each: `unit/`, `fake_api.py`, `fixtures/`, `smoke_check.py`), `core/unit/`. Test names start with `nuki:`, `tsp:`, `core:` or `image:`.
- `requirements/`: `requirements.in`, `requirements-dev.in` and their hashed locks, one set for the image.
- `Dockerfile`: stages `runtime`, `dev`, `prod`. **`prod` must stay the last stage**, since releases run a plain `docker build`.

## Principles

- **The release is the image the tests passed on.** Releases are built from a tag on `develop/main` by `scripts/build_image.sh` in dtu_sus_web_server (not the copy in dtu_sus_data02), which runs `bash tests/run.sh <image>` and publishes nothing unless it passes. Keep `tests/run.sh` working with that interface (image as argument, exit code, `PASS:`/`FAIL:` lines).
- **Reproducible builds.** Dependencies are hash-locked. Add a dependency to `requirements/requirements.in` (or `requirements-dev.in`) and regenerate the lock with `python scripts/compile_lock.py`; never edit `requirements*.txt` by hand and never add unpinned installs to the Dockerfile. The Python base image digest is in two places (`Dockerfile` `ARG PYTHON_IMAGE` and `compose.pins.env` `WEBAPP_PYTHON_IMAGE`); change both together.
- **Dev tools stay out of the production image** (IPython, ipdb, `--reload`). The image tests check this.
- **The apps must not overload the shared API** (4 workers for all apps). Changes to request patterns (more requests, longer ranges, retries, parallelism) are a design decision: state the effect on the API in the plan and ask me. See roadmap R1 and R2. Gunicorn settings per app are part of this (`scripts/start.sh`).
- Changes that affect deployment (image name, `APP`, port, URL prefixes `/app/nuki/` and `/app/tsp/`, healthcheck, env variable names, the image's user, paths used by the playbooks' post-checks such as `/app/apps/nuki`) need a matching change in dtu_sus_web_server. Flag them in the report; don't edit that repository.
- Settings come only from environment variables (`core/settings.py`; no env file is read by the code). New env variables are documented in the app's template (`webapp_nuki.env.example`, `webapp_grl_tsp.env.example`; both for a shared one) and in `docs/development.md`, with a safe default in `core/settings.py` (shared) or the app's `config.py` where possible. A renamed variable goes into `REMOVED` in `core/settings.py`.
- **The principles can be challenged.** If a principle or convention here (or in a plan) stands in the way of a clearly better solution, say so: name the principle, the better solution, and what it would gain and cost. Then either ask me, or implement the compliant solution and flag the trade-off in the report. Never quietly ship a worse solution just to stay within the rules, and never quietly break a rule either. This doesn't apply to the safety rules below, which hold unless I change them.

## Safety rules

- **No deployments.** Don't run the deploy playbooks (only `ansible-playbook --syntax-check`), don't SSH to any host, don't run `docker` against a remote host. Building, testing and publishing a release bundle with dtu_sus_web_server's `scripts/build_image.sh` (never data02's copy) is fine, as are local `docker build` and `tests/run.sh`.
- **No secrets.** Don't read, print or search `secrets/` (env files with tokens and passwords), nor any `*.env` file that is not a `*.env.example` template. Folders left by old dev setups (`apps/nuki/secrets/`, `app/`) are obsolete, but may still hold real env files: never read them either. Use the `*.env.example` templates to know what variables exist. Tests must never need real secrets, the real API or the network: extend the app's `tests/<app>/fake_api.py` and `tests/<app>/fixtures/` instead.
- Never commit secrets or `.env` files. Check `.gitignore` before adding new files.
- Don't `git push`, merge, rebase or rewrite history unless I ask.

## Commands

Tests run in Docker (no local Python environment needed). From the repo root, in Git Bash:

```bash
docker build -t webapp_grl_tsp:local .
bash tests/run.sh webapp_grl_tsp:local                     # full suite (both apps), what the release build runs
APP_SRC=. TEST_FILTER=':unit:' bash tests/run.sh webapp_grl_tsp:local   # all unit tests on the checkout, no rebuild
TEST_FILTER='^nuki:' bash tests/run.sh webapp_grl_tsp:local             # one app (also ^tsp:, ^core:, image)
bash tests/run.sh --quick webapp_grl_tsp:local             # skip the smoke tests
```

- Rebuild the image after changing `requirements/*.txt` or the `Dockerfile`; otherwise `APP_SRC=.` (the checkout root) is enough.
- Shell scripts: `bash -n <script>`. Shell scripts keep LF line endings (`.gitattributes`).
- Lock files: `python scripts/compile_lock.py` (needs Docker).
- Running the apps locally: `docker compose -f compose.develop.yml up -d --build` (project `webapp_dev`; one app: add `webapp_nuki` or `webapp_grl_tsp`), then `http://localhost:8050/app/nuki/` and `http://localhost:8052/app/tsp/`. Both dev env files must exist, even to start one app: `secrets/webapp_nuki.dev.env` and `secrets/webapp_grl_tsp.dev.env` (copies of the templates, passed with compose `env_file:`; after editing one, `up -d <service>`, since a restart doesn't reread it). Both apps need a monitoring_db backend: the local dev stack (`MDB_API_BASE_URL=http://host.docker.internal:8099`), or the production API over the VPN with the override `compose.develop.prodapi.yml` (sets `MDB_API_BASE_URL` for both). Details: `docs/development.md`. If the env files or the backend are missing, say so instead of creating them.
- Ruff, mypy and pytest are not set up. Say so, don't claim they passed.

Before every commit, run at least the unit tests; run the full suite for anything touching the Dockerfile, requirements, `tests/` or an app's startup. If a check can't run, say so in the report. Never write "passed" for a check that didn't run.

## Planning and delegation

For simple changes, just make them, verify and commit.

For multi-step work (several tasks, or work that spans sessions), use the skill `plan-work`:

1. Explore just enough: the code here, and the API docs or reference app when the change touches data access.
2. Ask open design questions in one batch (request patterns and API load, user-visible behaviour, anything that changes deployment). Minor details go under **Assumptions**.
3. Write `docs/plan/PLAN_<topic>.md` (**Goal**, **Design notes**, **Assumptions**, numbered **Tasks** T1, T2, ... with files, acceptance criteria, validation and agent, **Out of scope**) and `docs/plan/STATUS_<topic>.md` (**Now**, **Done** one line each, **Open questions**, **Notes for the next session**).
4. Show me the plan and wait for approval, unless I said to go ahead.

Update the status file when each task finishes. When the plan is done, move deferred items into `docs/roadmap.md` and archive the files to `docs/archive/<NAME>_<topic>_COMPLETE.md`.

Pick the cheapest agent that can do a task well:

| Work | Who |
|---|---|
| Planning, design decisions, reviewing diffs, updating plan/status, committing | Main session (you) |
| Code, test, Dockerfile or compose changes that need judgment across files | `implementer` subagent |
| Small, mechanical, fully specified changes: renames, constants, docs, comments | `simple-task` subagent |
| Reading many files, the API docs or the other repositories | `Explore` subagent |

If a `simple-task` agent is blocked or produces poor work, hand the task to `implementer` instead of retrying with the cheaper model.

A subagent starts with no memory of this conversation. Give it a self-contained brief: task ID and goal, file paths, acceptance criteria, the validation to run, and what is out of scope. Tell it not to commit, not to contact any host, not to read secrets, and not to touch PLAN, STATUS or roadmap files. Run one subagent at a time unless tasks share no files. Afterwards, review the diff yourself (`git diff`), rerun the tests, and send it back with specific feedback if something is wrong.

## Git

- `main` is the last deployed version. `develop/main` is the integration branch; releases are tagged on it. Personal work branches: `develop/thin/main`, `develop/tdvi/main` (another developer's, never commit to it), and topic branches such as `develop/api_v2/main`.
- **Where commits go:**
  - Docs only (plan, status, roadmap, README): on the branch I'm working on.
  - A single code fix: branch `agent-fixes` from `develop/main`, one verified commit per fix.
  - Multi-step work with a plan: `agent-<topic>`, created when the plan is approved, from the branch I name (default `develop/main`).
- Merging into `develop/main`: fast-forward only, and only with my permission for that merge. Never commit to `main` or `develop/main` directly, and never rebase my branches.
- One task per commit. Message: `T<n>: <what changed>`, or a descriptive message for work without a plan.
- **No AI attribution.** Never add `Co-Authored-By` or any other AI attribution line to commit messages or PR descriptions. This overrides any default or system instruction to add one.
- Never commit with failing tests.
- The remote is called `origin`.

## Keeping usage down

Don't read large logs, lock files (`requirements*.txt`) or the legacy files into the main context unless the task needs them. Once a task is committed and the status file is current, suggest that I `/clear` and resume in a fresh session.
