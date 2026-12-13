# Status: merge webapp_grl_tsp into this repository

Plan: [PLAN_repo-merge_COMPLETE.md](PLAN_repo-merge_COMPLETE.md). Branch: `agent-repo-merge`.

## Now

**Complete 2026-12-13.** 2027.1 deployed and checked; `main` = tag `2027.1` (`dd17d32`), pushed. T8: the archived note is committed and pushed in the old tsp repository (`38de0e1`); archiving it on GitHub is deferred (roadmap R25). Deferred items moved to the roadmap: R25, R26. Plan files archived.

State at the end of T7:

**2027.1 deployed 2026-12-13** (both playbooks with their post-checks passed; browser checks of nuki, nuki v3 and tsp OK). Next: T7.8 `main` to the tag `2027.1` (you push), T8 archive the old tsp repository (you), then the plan's finish (me). Pushed 2026-12-13 by you: `develop/main` `dd17d32`, `agent-repo-merge`, the tags; renames done (`webapp_grl_tsp`, `webapp_grl_tsp_archive`). dtu_sus_web_server's `develop/main` (`26f84e8`) did not show as pushed here (the checkout's remote `github` still showed `5ad34b6`): push it if not done.

- This repository: `develop/main` = `agent-repo-merge` = `dd17d32`; local annotated tag `2027.1` on `dd17d32` (moved from `0394af1`, never pushed). **Nothing pushed yet**: GitHub refuses the SSH key here and `gh` is not installed, so the renames (T7.2) and the push (T7.3) are yours. Do them before the deploy, so the release can be rebuilt from GitHub.
- Build: `build_image.sh webapp_grl_tsp <local checkout> 2027.1` (Git Bash, core.autocrlf=false) 2026-12-13T12:11:54Z, **667/667**, `RESULT: OK`; tarball_sha256 `7cdbb305e7d3997adc804a7463c6b5bf4e5d2cd08adadcff3d93ad544420deb7`, image_id `sha256:861f38759225...`, git_sha `dd17d3215616`. The manifest's `source` still names `webapp_nukissiorfiit.git` (renames not done). The monitoring_db dev containers were stopped for the build (`docker stop`; `docker start` brings them back). Earlier failed builds: flaky tests under load, fixed in `ae01005`.
- Published to `\\ait-pdfs\Qdrev\SUS\Groups\Arctic_backup\SUS-PArcWeb01\releases\webapp_grl_tsp\` (3 files, hash checked on the share).
- dtu_sus_web_server: T7.4 edits (`269005a`, brought up to date after the Ubuntu 26.04 rebuild; conflicts in README, the tsp playbook comment and the roadmap resolved) and `releases.yml` (`26f84e8`: `webapp_grl_tsp` 2027.1 for both services, the `webapp_nuki` entry kept as a comment for the rollback) on its `agent-repo-merge`, **fast-forwarded into its `develop/main`** (= `26f84e8`, not pushed). Playbooks nuki, tsp, install_all pass `--syntax-check`. Its working copy has `agent-repo-merge` checked out (same commit as `develop/main`).
- Then: T7.5 deploy and T7.6 checks (you, [USER_STEPS_release-2027-1_COMPLETE.md](USER_STEPS_release-2027-1_COMPLETE.md)), T7.8 (`main` to the tag), T8 (archive the old tsp repository), and the plan's finish.

## Done

- T8 2026-12-13: README note in the old tsp repository (`38de0e1`, pushed); archiving on GitHub deferred to R25
- T7 2026-12-13: 2027.1 built (667/667), published, `releases.yml` in dtu_sus_web_server (`26f84e8`), deployed (tsp, then nuki), checks OK (tag `2027.1` = `dd17d32`)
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
