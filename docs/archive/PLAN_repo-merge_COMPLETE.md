# Plan: merge webapp_grl_tsp into this repository

Status: **complete (2026-12-13): release 2027.1 deployed 2026-12-13; T8 (archiving the old repository on GitHub) deferred to roadmap R25**. Roadmap: R19 (new). Branch: `agent-repo-merge` (from `develop/main`).

## Goal

1. One repository holds the nuki app and the GRL TSP app, with the history of both.
2. One image, built and tested by dtu_sus_web_server's `scripts/build_image.sh` as today. An env variable `APP` picks the app a container runs. Each app keeps its own container, URL prefix and access rules on sus-parcweb01.
3. Both apps behave exactly as today after the first release from the merged repository: same pages, same requests to the API, same gunicorn settings.
4. A `core/` package that both apps import, proven with the first shared module (`trumpet.py`, identical in both apps today). The rest of the code is shared step by step in later plans (R20).
5. The layout leaves room for more apps: a public TSP app with selected boreholes (R21) and public pages for other projects.

Why one repository rather than a shared library: the shared code (API client, raw series, plot builders, cards) will change often while the two apps converge. With a separate library, every change would need a library release plus a hash-locked bump and re-lock in each app. In one repository a change and its effect on every app land in one commit, tested together. The public/private split is kept by deployment (separate containers, nginx, later API tokens), not by repository.

## Current state

- **nuki** (this repo): `app/app.py` imports `config`, `v2`, `v3` as top-level modules (`app/app.py:10,26-28`), so `app/` is the import root. Lock: `app/requirements*.in` → hashed `requirements*.txt` via `scripts/compile_lock.py`. Dockerfile: user `plotly` uid 30000, `gunicorn --workers 4 --timeout 120 app:server` (`Dockerfile:83`), healthcheck on `/app/nuki/` (`Dockerfile:81-82`). Env: `BACKEND_API_BASE_URL`, env file mounted as `/app/secrets/.env.production` with `APP_ENV=production`. Tags `2026.1` … `2026.6.1`, `V0.1`, `V0.2`.
- **tsp** (`webapp_grl_tsp`): flat modules under `app/` (`app.py` 77 lines, `callbacks.py` 574, `trumpet.py` 399, `api_client.py` 326, `figures.py` 252, `rawseries.py` 174, `layout.py`, `texts.py`, `config.py`), imported as top-level modules (`import api_client`). URL prefix `/app/tsp/` (`app/app.py:33`). Same Dockerfile stages and base image digest as nuki; user `tsp` uid 30001; `gunicorn --workers 2 --worker-class gthread --threads 4 --timeout 120 --preload` (`Dockerfile:53`); healthcheck on `/app/tsp/`. Env: `MDB_API_BASE_URL`, `MDB_API_*`, `TSP_*` via compose `env_file`. Same lock approach (`TSP_UV_VERSION` in `compose.pins.env`); deps are a subset of nuki's plus `numpy`. `tests/run.sh` with the same interface as nuki's. No auth in the app (nginx basic auth on web01). No roadmap of its own: its items are in dtu_sus_web_server's roadmap (W7, W11 public TSP, W16 CAS). Branches `main`, `develop/main`; tags `2026.1`, `2026.2` (these names are also nuki tags).
- **Shared code today is copied**: `app/v2/trumpet.py` is tsp's `trumpet.py` with a two-line note added; `rawseries.py` differs in ~75 lines; nuki's `api_client.py` (1234 lines) has grown far beyond tsp's (326).
- **Deployment** (dtu_sus_web_server): `docker/compose_webapp_nuki.yml` (service `webapp-nuki`, image `webapp_nuki:${WEBAPP_NUKI_VERSION}`) and `docker/compose_webapp_grl_tsp.yml` (service `webapp-grl-tsp`, image `webapp_grl_tsp:${WEBAPP_GRL_TSP_VERSION}`); nginx `/app/nuki/` (public) and `/app/tsp/` (`auth_basic`); `ansible/vars/releases.yml` entries `webapp_nuki` 2026.6.1 and `webapp_grl_tsp` 2026.2; one playbook per app.
- **monitoring_db read API has no authentication** (`dtu_sus_monitoring_db/docs/read_api.md:3`): access is limited by the network. Scoped tokens are now on its roadmap (added 2026-12-11), the prerequisite for R21.

## Design notes

**Repository layout after the merge**

```
apps/nuki/        today's app/ (app.py, config.py, v2/, v3/), import root for the nuki app
apps/tsp/         tsp's app/, import root for the tsp app
core/             shared package, imported as `core.<module>` by both apps
requirements/     requirements.in, requirements-dev.in and the hashed locks (one set for the image)
tests/run.sh      entry point (same interface), runs every app's layers
tests/nuki/, tests/tsp/   each app's unit tests, fake API, fixtures, smoke check
docs/             this repo's docs; tsp's archived plans under docs/archive/tsp/
Dockerfile        stages runtime, dev, prod (prod last)
```

- **Imports.** Each app keeps its own import root, so neither app's imports change in this plan: gunicorn runs with `--chdir /app/apps/$APP`, and `/app` is on `PYTHONPATH` so `import core.trumpet` works from both. Only one app runs per process, so tsp's flat `api_client` and nuki's `v2.api_client` never meet. Later plans (R20) can turn the apps into packages if that helps.
- **App selection.** `APP` (`nuki` or `tsp`, no default: a container without it stops with a clear error). A small start script reads `APP` and runs gunicorn with that app's settings from `apps/<app>/gunicorn.conf.py`, which keep today's values (nuki: 4 sync workers, timeout 120; tsp: 2 gthread workers × 4 threads, timeout 120, preload). The healthcheck reads the URL prefix from the same per-app settings (`/app/nuki/` or `/app/tsp/`).
- **Image.** One user. Default: keep uid 30000 (`plotly`, renamed to a neutral name such as `webapp`); the tsp container's uid changes from 30001 to 30000 (it has no volumes, so this should not matter: check in T6). The dev stage keeps `--reload` and dev tools; the image tests check the prod stage for both apps.
- **Env variables.** Unchanged per app in this plan (`BACKEND_API_BASE_URL` for nuki, `MDB_API_*`/`TSP_*` for tsp, each app's own `config.py`). Unifying them belongs with the shared API client (R20). The only new variable is `APP`.
- **History.** tsp is imported with `git filter-repo` on a scratch clone (`--to-subdirectory-filter apps/tsp --tag-rename '':'tsp-'`), then merged into `agent-repo-merge` with `--allow-unrelated-histories`. Every tsp file keeps its own history (`git log --follow`). tsp's tags become `tsp-2026.1`, `tsp-2026.2`, since `2026.1` and `2026.2` are already nuki tags.
- **Name, versions and image.** The merged repository and image are called `webapp_grl_tsp` (decided 2026-12-11; a better name can come later, GitHub redirects renamed repositories). The work happens in this checkout; on GitHub the old tsp repository is renamed `webapp_grl_tsp_archive` and archived, then `webapp_nukissiorfiit` is renamed `webapp_grl_tsp` (old nuki URLs redirect; no force push, the old tsp history stays untouched in the archive). One version for both apps: the first merged release is `2027.1`, above both apps' current versions (nuki 2026.6.1, tsp 2026.2). Both compose services run `webapp_grl_tsp:2027.1`.
- **Effect on the API: none.** No request code, chunking, parallelism or gunicorn concurrency changes. The `trumpet.py` move is pure computation.
- **Public/private boundary.** Unchanged in this plan: separate containers, nginx basic auth for `/app/tsp/`. The intended end state: each app's container has its own API token, scoped in monitoring_db to the stations it may read (monitoring_db roadmap, added 2026-12-11), so the public TSP app (R21) cannot read other boreholes even if a page has a bug. Auth (CAS, W16) stays out of `core/`.

## Assumptions

- The renames on GitHub are your step (T7). The local folder `webapp_nukissiorfiit` can keep its name until you choose to re-clone.
- History import from the local tsp clone at `develop/main`; `git-filter-repo` installed by you before T1 (`pip install git-filter-repo`).
- tsp's `main` equals its deployed 2026.2 and `develop/main` has nothing unreleased that should be left out (checked in T1; if not, T1 stops and asks).
- One lock for the image: the union of both apps' `requirements.in` (tsp adds `numpy`, which pandas already pulls in). Version ranges are compatible (checked: both `dash>=4.3,<5`, `plotly>=6.8,<7`, `pandas>=3.0,<4`).
- Line endings follow this repo's `.gitattributes`; tsp files may be renormalized once in T2 (whitespace-only diff, its own commit).
- Agents and skills in `.claude/` stay this repo's; tsp has none.
- The old tsp repository is archived (read-only) on GitHub after the first merged release, with a README pointing here.

## Tasks

### T1. Import tsp with its history
- Files: new `apps/tsp/` (whole tsp tree for now), tags `tsp-2026.1`, `tsp-2026.2`.
- Acceptance: `git log -- apps/tsp` shows tsp's commits; nuki files untouched; tsp tags present under the new names; the nuki suite still passes (tsp files are not yet built or tested).
- Validation: `bash tests/run.sh webapp_nuki:local` after `docker build`.
- Agent: main session (git operations only).
- Deployment impact: none.

### T2. Move both apps into the new layout, one image
- Files: `app/` → `apps/nuki/`; tsp's `app/` → `apps/tsp/` (tsp's top-level files: Dockerfile, compose, tests, scripts merged or dropped as below); `requirements/`; `Dockerfile` (one image, start script, `APP`, per-app `gunicorn.conf.py`, healthcheck by app, one user); `scripts/compile_lock.py` (one lock, new paths); `compose.pins.env` (one set of pins); `.gitignore`, `.gitattributes`.
- Acceptance: `docker build` gives one image; `APP=nuki` serves `/app/nuki/` and `APP=tsp` serves `/app/tsp/` with today's gunicorn settings; missing or unknown `APP` exits with a clear message; dev tools absent from the prod stage; `prod` is the last stage; base image digest in both places.
- Validation: lock regenerated with `python scripts/compile_lock.py`; full suite (T3) must pass before commit, so T2 and T3 are committed together if T2 alone cannot pass the tests.
- Agent: implementer.
- Deployment impact: image name, `APP` per service, uid of the tsp container (listed in T6).

### T3. One test entry point for both apps
- Files: `tests/run.sh`; `tests/nuki/` (today's `tests/` contents), `tests/tsp/` (tsp's tests); image and smoke layers run once per app.
- Acceptance: `bash tests/run.sh <image>` keeps its interface (image argument, `--quick`, `TEST_FILTER`, `APP_SRC`, `PASS:`/`FAIL:` lines, exit code) and runs every test from both repos, with test names prefixed by app (e.g. `nuki:unit:...`, `tsp:smoke:...`); the count is at least the sum of both suites today (nuki 515, tsp: count in T1).
- Validation: full suite; `bash -n tests/run.sh`.
- Agent: implementer (together with T2).
- Deployment impact: none.

### T2b. No sudo in the release image (added 2026-12-12)
- Files: `Dockerfile` (sudo and the sudoers entry only in the dev stage), `tests/run.sh` (image check per app: the app user cannot use sudo and is not in group `sudo`).
- Acceptance: the prod image has no passwordless sudo for either app; the dev stage keeps it; full suite passes.
- Validation: full suite; the new checks fail on the image before the change.
- Agent: main session.
- Deployment impact: none (nothing on web01 uses sudo in the containers).

### T4. Development compose and env templates
- Files: `compose.develop.yml` (+ `compose.develop.local.yml`): one build, services for nuki (port 8050) and tsp (port 8052); `webapp_nuki.env.example`, `webapp_grl_tsp.env.example` (moved, `APP` documented); `CROSS_REPO_DEV_README.md`.
- Acceptance: `docker compose ... config` validates; both services start against a local backend when the dev env files exist (if they don't, say so rather than creating them).
- Validation: `docker compose -f compose.develop.yml config`; unit tests.
- Agent: implementer.
- Deployment impact: none (dev only).

### T5. First shared module: `core/trumpet.py`
- Files: `core/__init__.py`, `core/trumpet.py` (from `apps/nuki/v2/trumpet.py`, without the "ported" note); both apps import it; delete the two copies; tests of the trumpet computation move to `tests/core/` and run once.
- Acceptance: no copy of `trumpet.py` left in `apps/`; both apps' tests pass; pages unchanged.
- Validation: full suite.
- Agent: implementer.
- Deployment impact: none.

### T6. Docs and the deployment change list
- Files: `CLAUDE.md` (layout, commands, related repos: tsp now lives here; drop the reference-implementation note), `README.md` (merged, both apps, release command with the new repo URL), `.claude/agents/*.md`, `.claude/skills/plan-work/SKILL.md`, `docs/roadmap.md` (tsp items from dtu_sus_web_server's roadmap that concern the app code: W7, W9(c) noted), `docs/archive/tsp/` (tsp's archived plans), a `docs/archive/USER_STEPS_release-2027-1_COMPLETE.md` with the exact dtu_sus_web_server changes for you.
- Acceptance: no doc says "webapp_grl_tsp repository" except as history; the user steps list every deployment change: image `webapp_grl_tsp` in `releases.yml` (one entry for both services, repo URL unchanged after the renames) and both compose files, `APP=nuki` / `APP=tsp`, the uid change for tsp (check volumes and file ownership), healthcheck unchanged by URL, playbooks building/loading one image.
- Validation: read-through; unit tests.
- Agent: simple-task for the mechanical edits, main session for the user steps.
- Deployment impact: this task writes them down; you apply them in dtu_sus_web_server.

### T7. Rename, release and deploy
- Agent: you.
- Steps (exact commands in the USER_STEPS file from T6): fast-forward `develop/main` to `agent-repo-merge`; on GitHub rename `webapp_grl_tsp` → `webapp_grl_tsp_archive`, then `webapp_nukissiorfiit` → `webapp_grl_tsp`; update the `origin` URL; push branches and tags (`tsp-*` included); tag `2027.1`; build with dtu_sus_web_server's `scripts/build_image.sh webapp_grl_tsp https://github.com/tingeman/webapp_grl_tsp.git 2027.1`; apply the dtu_sus_web_server changes; deploy both services; check `/app/nuki/` (public) and `/app/tsp/` (basic auth) in a browser.
- Deployment impact: as listed in T6.

### T8. Archive the old tsp repository
- Agent: you.
- Steps: README in `webapp_grl_tsp_archive` pointing to the merged repository, archive it on GitHub (read-only).

## Out of scope

- Sharing the API client, raw series, figure builders and cards (R20). One plan per step, each with its own statement of API load if request code changes.
- Unifying env variable names (`BACKEND_API_BASE_URL` vs `MDB_API_BASE_URL`) and the config modules (R20).
- The public TSP app with selected boreholes (R21; dtu_sus_web_server W11). Needs monitoring_db's scoped tokens first.
- CAS login for tsp (dtu_sus_web_server W16).
- Turning the apps into proper Python packages.
