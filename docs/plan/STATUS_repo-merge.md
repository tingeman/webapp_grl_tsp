# Status: merge webapp_grl_tsp into this repository

Plan: [PLAN_repo-merge.md](PLAN_repo-merge.md). Branch: `agent-repo-merge`.

## Now

T7 in progress (2026-12-12, interrupted: you shut down). State:

- Done: T7.1 (`develop/main` fast-forwarded to `0394af1`). CLAUDE.md safety rule changed (`8d15306`, on `agent-repo-merge` only, after `develop/main`). Local annotated tag `2027.1` on `0394af1` (**not pushed**).
- Blocked, needs you: **push** (GitHub refuses the SSH key from Git Bash and PowerShell; `ssh-agent` is stopped) and the **GitHub renames** (`gh` not installed). Nothing is pushed yet.
- **Build of 2027.1 failed twice, no bundle written**, on flaky tests under load (the build runs the apps' unit containers side by side): run 1 the timing tests `core:unit: trumpet ... under 1 s` (1.05 s) and `tsp:unit: rawseries ... under 1 s` (1.11 s); run 2 `tsp:unit: api_client: at most MDB_API_MAX_PARALLEL ...` (3 != 2). Cause of the last: `tests/tsp/fake_api.py` counted a request as in flight until after its answer was written, so the client's next request could arrive first (the client itself is limited by `ThreadPoolExecutor(max_workers=2)`). Fix in the working tree (see below): the fake API stops counting before writing the answer; the two timing tests take the best of 3 runs (same 1 s limit).
- Test fix committed (`ae01005`, 2026-12-12). Full suite: 665 of 667 passed on the first run; the 2 tsp smoke failures (concurrency Loads timed out, a worker exited) came from the machine (0.5 GB free memory, 80 % CPU, the monitoring_db dev stack running); the rerun of `^tsp:smoke` passed 9 of 9. **Free memory before the release build** (stop the dev stacks, close heavy programs), or the build may fail the same way.
- Next: **move the local tag `2027.1`** to the new `develop/main` (ff `develop/main` to `agent-repo-merge` first: needs your OK, as does moving the tag, though it was never pushed), rebuild with `GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.autocrlf GIT_CONFIG_VALUE_0=false scripts/build_image.sh webapp_grl_tsp /c/thin/02_Code/python_web_apps/webapp_nukissiorfiit 2027.1` in dtu_sus_web_server (keep the machine idle while it runs), publish to the share, fill in `releases.yml`, commit there.
- **2026-12-13: the T7.4 edits in dtu_sus_web_server are committed on its branch `agent-repo-merge` (`1244f5b`, parent `6e4a60e`), and `develop/main` there is clean again**, because the Ubuntu 26.04 rebuild (another session, its `USER_STEPS_rebuild-2604`) deploys from `develop/main` and refuses a dirty working copy. 2026-12-13, after the rebuild: brought up to date on the rebuild's `develop/main` (`25be946`) as `269005a`, which is now that repository's `agent-repo-merge` (checked out there; `develop/main` there stays at `25be946` until you allow the fast-forward); conflicts in README (runners line: `web_data`), the tsp playbook (comment: `web_proxy`) and roadmap (W6 from the rebuild, W7 → R23) resolved; webapp and install_all playbooks pass `--syntax-check`. The `releases.yml` entry goes onto that branch too; until it exists, the branch can't deploy nuki or tsp (its playbooks expect the `webapp_grl_tsp` 2027.1 image).
- T7.4 edits (11 files: both compose files with `APP`, both playbooks with `release_image_service: webapp_grl_tsp` and `/app/start.sh --check-api`, tsp user 30000, docs, roadmap W7/W9). Both playbooks pass `--syntax-check`. Missing: the `releases.yml` entry (needs the build's tarball_sha256 and image_id), then one commit there.

## Done

- T1 2026-12-11: tsp imported with its history under `apps/tsp/` (git filter-repo, from tsp `develop/main` = `main` = 8fd8a78, the deployed 2026.2); tags `tsp-2026.1`, `tsp-2026.2`; nuki 515 tests pass, tsp's own suite from `apps/tsp` 144 (`293ef15`)
- T2, T3 2026-12-12: `apps/nuki`, `apps/tsp`, `core/`, `requirements/`, one image (`scripts/start.sh`, `APP` required, gunicorn PID 1 with each app's current settings, user `webapp` uid 30000, `apps/nuki/secrets` → `/app/secrets` link so the production mount is unchanged), one lock, `tests/run.sh` for both apps (`APP_SRC` = checkout root); 661 tests pass (`3c19024`)
- T2b 2026-12-12: no sudo in the release image, dev stage only; image checks per app; 663 tests (`a5789a7`)
- T4 2026-12-12: one dev compose `compose.develop.yml` (project `webapp_dev`, nuki :8050, tsp :8052, nginx as profile `nginx`), `compose.develop.local.yml` and `compose.develop.tsp.yml` removed, dev container and env templates (`APP`) updated; both apps started and answered 200 against the local backend (`e749bdf`)
- T6 2026-12-12: CLAUDE.md, README (both apps), agents, plan-work skill, roadmap (title, R23 = W7), test docstrings and fixture README for the new layout; your steps for 2027.1 with every dtu_sus_web_server change. Found: nuki's API post-check (`from config import settings`) fails in the new image (WORKDIR `/app`); fixed with `/app/start.sh --check-api` (the API check of the app `APP` selects, from its own settings), which both playbooks now use, so they name no app paths; tsp's post-checks run as uid 30000; 663 tests pass (`13afde4`)
- T5 2026-12-12: `core/trumpet.py` shared by both apps, both copies removed; its 31 tests moved to `tests/core/unit/` (`core:unit:` layer, fixtures read from `tests/tsp/fixtures/`); 663 tests pass (`756a98c`)

## Open questions

1. ~~Package versions for tsp.~~ Decided 2026-12-12: tsp runs nuki's (slightly older) versions in 2027.1 (dash 4.3.0, pandas 3.0.3, plotly 6.8.0, numpy 2.5.0, gunicorn 26.0.0); both apps are upgraded together in a later lock update.
2. ~~Passwordless sudo in the production image.~~ Fixed in T2b (your decision 2026-12-12). The unused OS packages and build tools in the runtime stage are roadmap R22.

Answered 2026-12-11: name `webapp_grl_tsp` for repository and image (via GitHub renames, see PLAN Design notes); history with `git-filter-repo` (you install it); first merged release `2027.1`.

## Notes for the next session

- Left after T6 (small, for later; candidates for the roadmap at the finish): `compose.prod.yml` is stale (no `APP`, comments about another app; not referenced anywhere): fix or delete. Comments and docstrings in `apps/` still name old repo paths (`app/v2/`, `app/v3/`, `tests/unit/...`, `app/assets/`) and "webapp_grl_tsp's" in the old sense (nuki's `api_client.py`, `v3/plots/style.py`, `v3/plots/trumpet.py`, `v3/cards/trumpet.py`): one mechanical pass.

- Dev stack (T4): `docker compose -f compose.develop.yml up -d --build`. Your old dev container `webapp-nuki` (project `nuki`, old layout) still holds port 8050 and the name: remove it first (`docker rm -f webapp-nuki`). The untracked `app/secrets/` (old mount point) can be deleted after that. `nginx/nginx.conf` (dev) proxies only `/app/nuki/`.
- T6 leftovers from T5: `tests/tsp/fixtures/README.md` still names old paths (`tests/fixtures/record.py`, `tests/fake_api.py`); `core/` is outside nuki's AST checks on `apps/nuki/v2/*.py` (fine for pure numpy code, worth a core-wide check when more code moves there).
- T2 deviations from the plan: per-app gunicorn settings live in `scripts/start.sh`, not `apps/<app>/gunicorn.conf.py`, so PID 1's command line stays exactly today's (the smoke tests compare it); pins renamed to `WEBAPP_PYTHON_IMAGE`, `WEBAPP_UV_VERSION` in `compose.pins.env`.
- Still naming `./app` / old names (T4, T6): `compose.develop.yml`, `compose.develop.tsp.yml`, `.devcontainer/`, CLAUDE.md, README (`NUKI_PYTHON_IMAGE`, `APP_SRC=app`), some test docstrings (`app/v2/...`, `tests/fixtures/...`).
- Deploy-visible (for T6's user steps): image `webapp_grl_tsp`; `APP=nuki` / `APP=tsp` required (without it the container exits 2, never healthy); tsp uid 30001 → 30000, user name `webapp` (a comment in `compose_webapp_nuki.yml` names `plotly`); code now under `/app/apps/<app>`; unchanged: `/app/secrets/.env.production` mount, `APP_ENV`, port 8050, URL prefixes, healthcheck URLs.
- `app/secrets/` (untracked dev mount point) was left in place; the dev compose in T4 must mount the nuki dev env where `apps/nuki/secrets` resolves (`.dockerignore` keeps secrets out of the build context).

- `trumpet.py` is identical in both apps apart from a note (checked 2026-12-11), hence T5. `rawseries.py` differs in ~75 lines and `api_client.py` very much (nuki 1234 lines, tsp 326): those are R20.
- T3 baseline: nuki 515 + tsp 144 = at least 659 tests. tsp's suite runs today with `docker build -t webapp_grl_tsp:import apps/tsp` and `cd apps/tsp && bash tests/run.sh webapp_grl_tsp:import`.
- `git log --follow` works on tsp files back to tsp's first commits (e.g. `apps/tsp/app/trumpet.py`). tsp's commit ids are rewritten: its deployed 8fd8a78 is `ca04260` here.
- git-filter-repo was used for T1 only and has been uninstalled again (2026-12-11). If needed again, install it with conda (`conda install -c conda-forge git-filter-repo`).
- The tsp files use different line endings from nuki's; compare with `diff --strip-trailing-cr`.
