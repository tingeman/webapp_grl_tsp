# Status: merge webapp_grl_tsp into this repository

Plan: [PLAN_repo-merge.md](PLAN_repo-merge.md). Branch: `agent-repo-merge`.

## Now

T2b and T4 done. Next: T5 (implementer): `core/trumpet.py`. Open question 1 (tsp's package versions) waits for you; default: keep for 2027.1.

## Done

- T1 2026-12-11: tsp imported with its history under `apps/tsp/` (git filter-repo, from tsp `develop/main` = `main` = 8fd8a78, the deployed 2026.2); tags `tsp-2026.1`, `tsp-2026.2`; nuki 515 tests pass, tsp's own suite from `apps/tsp` 144 (`293ef15`)
- T2, T3 2026-12-12: `apps/nuki`, `apps/tsp`, `core/`, `requirements/`, one image (`scripts/start.sh`, `APP` required, gunicorn PID 1 with each app's current settings, user `webapp` uid 30000, `apps/nuki/secrets` → `/app/secrets` link so the production mount is unchanged), one lock, `tests/run.sh` for both apps (`APP_SRC` = checkout root); 661 tests pass (`3c19024`)

- T2b 2026-12-12: no sudo in the release image, dev stage only; image checks per app; 663 tests (`a5789a7`)
- T4 2026-12-12: one dev compose `compose.develop.yml` (project `webapp_dev`, nuki :8050, tsp :8052, nginx as profile `nginx`), `compose.develop.local.yml` and `compose.develop.tsp.yml` removed, dev container and env templates (`APP`) updated; both apps started and answered 200 against the local backend (`e749bdf`)

## Open questions

1. **Package versions for tsp.** The one lock kept nuki's versions, so tsp moves back from its 2026.2 versions (dash 4.5.0 → 4.3.0, pandas 3.1.0 → 3.0.3, plotly 6.9.0 → 6.8.0, numpy 2.5.4 → 2.5.0, gunicorn 26.2.0 → 26.0.0, others). All tsp tests pass. Alternative: upgrade the lock for both apps (nuki then runs versions it hasn't been released with). Default: keep as is for 2027.1, upgrade both later in one change.
2. ~~Passwordless sudo in the production image.~~ Fixed in T2b (your decision 2026-12-12). Left: the runtime stage still installs nuki's OS packages (build-essential, gdal, postgresql-client, git, mc, nano ...), most likely unused at runtime; a candidate for a later roadmap item (smaller image, smaller attack surface).

Answered 2026-12-11: name `webapp_grl_tsp` for repository and image (via GitHub renames, see PLAN Design notes); history with `git-filter-repo` (you install it); first merged release `2027.1`.

## Notes for the next session

- Dev stack (T4): `docker compose -f compose.develop.yml up -d --build`. Your old dev container `webapp-nuki` (project `nuki`, old layout) still holds port 8050 and the name: remove it first (`docker rm -f webapp-nuki`). The untracked `app/secrets/` (old mount point) can be deleted after that. `nginx/nginx.conf` (dev) proxies only `/app/nuki/`.

- T2 deviations from the plan: per-app gunicorn settings live in `scripts/start.sh`, not `apps/<app>/gunicorn.conf.py`, so PID 1's command line stays exactly today's (the smoke tests compare it); pins renamed to `WEBAPP_PYTHON_IMAGE`, `WEBAPP_UV_VERSION` in `compose.pins.env`.
- Still naming `./app` / old names (T4, T6): `compose.develop.yml`, `compose.develop.tsp.yml`, `.devcontainer/`, CLAUDE.md, README (`NUKI_PYTHON_IMAGE`, `APP_SRC=app`), some test docstrings (`app/v2/...`, `tests/fixtures/...`).
- Deploy-visible (for T6's user steps): image `webapp_grl_tsp`; `APP=nuki` / `APP=tsp` required (without it the container exits 2, never healthy); tsp uid 30001 → 30000, user name `webapp` (a comment in `compose_webapp_nuki.yml` names `plotly`); code now under `/app/apps/<app>`; unchanged: `/app/secrets/.env.production` mount, `APP_ENV`, port 8050, URL prefixes, healthcheck URLs.
- `app/secrets/` (untracked dev mount point) was left in place; the dev compose in T4 must mount the nuki dev env where `apps/nuki/secrets` resolves (`.dockerignore` keeps secrets out of the build context).

- `trumpet.py` is identical in both apps apart from a note (checked 2026-12-11), hence T5. `rawseries.py` differs in ~75 lines and `api_client.py` very much (nuki 1234 lines, tsp 326): those are R20.
- T3 baseline: nuki 515 + tsp 144 = at least 659 tests. tsp's suite runs today with `docker build -t webapp_grl_tsp:import apps/tsp` and `cd apps/tsp && bash tests/run.sh webapp_grl_tsp:import`.
- `git log --follow` works on tsp files back to tsp's first commits (e.g. `apps/tsp/app/trumpet.py`). tsp's commit ids are rewritten: its deployed 8fd8a78 is `ca04260` here.
- git-filter-repo was used for T1 only and has been uninstalled again (2026-12-11). If needed again, install it with conda (`conda install -c conda-forge git-filter-repo`).
- The tsp files use different line endings from nuki's; compare with `diff --strip-trailing-cr`.
