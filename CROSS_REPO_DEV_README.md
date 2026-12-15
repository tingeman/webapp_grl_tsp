# Cross-Repo Development Guide

This file is the operational guide for cross-repo local development and the place to document ongoing intended usage and workflow changes.

## TODOs
[] Ensure backend settings are in development and production .env files. Currently app is falling back to hard coded default settings (Release-C fix) See webapp_nuki.env.example for the variables and defaults.


## Scope

Repositories in shared workspace:
- Backend: `dtu_sus_monitoring_db`
- Frontend: `webapp_nukissiorfiit` (to be renamed `webapp_grl_tsp`): both apps, nuki
  (`apps/nuki/`) and GRL TSP (`apps/tsp/`), from one image

Goals:
- Keep existing production/remote-db settings intact.
- Use a local override path for development against local backend DB.

## Local Development Path (Current)

### Backend (local monitoring_db develop stack)
Start it from the backend repo (`dtu_sus_monitoring_db`) as described there (its README and `CLAUDE.md`).
Both apps read the API at host port 8099, reached from the containers as
`http://host.docker.internal:8099`: nuki through `BACKEND_API_BASE_URL` in its dev env file
(see `webapp_nuki.env.example`), tsp through `MDB_API_BASE_URL`, set in `compose.develop.yml`.

### Frontend (one compose file, both apps)
`compose.develop.yml` (project `webapp_dev`) builds the Dockerfile's `dev` stage once (image
`webapp_grl_tsp:dev`) and runs one service per app, each with its `APP`:

| Service | Container | `APP` | URL |
|---|---|---|---|
| `webapp_nuki` | `webapp-nuki` | `nuki` | <http://localhost:8050/app/nuki/> |
| `webapp_grl_tsp` | `webapp-grl-tsp-dev` | `tsp` | <http://localhost:8052/app/tsp/> |

`./apps` and `./core` are mounted over `/app/apps` and `/app/core`, so gunicorn `--reload`
picks up code changes. Rebuild (`--build`) after a change to `requirements/*.txt` or the
`Dockerfile`.

From frontend repo root:

```powershell
docker compose -f .\compose.develop.yml up -d --build                    # both apps
docker compose -f .\compose.develop.yml up -d --build webapp_nuki        # nuki only
docker compose -f .\compose.develop.yml up -d --build webapp_grl_tsp     # tsp only
docker compose -f .\compose.develop.yml logs -f webapp_nuki
docker attach webapp-nuki                                                # ipdb; detach with Ctrl-P Ctrl-Q
```

### Alternative backend: the production API (read only, over the VPN)

To check pages with real data before a release, without the local monitoring_db stack, add
the override `compose.develop.prodapi.yml`: both apps then read the production API on data02
(`http://192.38.87.126/mdb`; the IP address, as the host name gets 400 from Django's
`ALLOWED_HOSTS`). Needs the DTU VPN (checked 2026-12-15: containers reach it through the
host's VPN).

One-time setup for nuki (its env file overrides the container environment): copy
`secrets/webapp_nuki.dev.env` to `secrets/webapp_nuki.dev-prodapi.env` and set
`BACKEND_API_BASE_URL=http://192.38.87.126/mdb` in the copy. tsp needs nothing.

```powershell
docker compose -f .\compose.develop.yml -f .\compose.develop.prodapi.yml up -d --build
docker compose -f .\compose.develop.yml down        # back to the local backend: start without the override
```

The production API is shared by the live apps (4 workers): browse as a user would, and avoid
repeated Full-mode loads of long periods and large downloads. When monitoring_db requires API
tokens (roadmap R27), the dev apps need theirs as well.

### Optional: start frontend nginx too (serves ports 80/443, nuki only)

`nginx_nuki` is in the compose profile `nginx`, so it starts only when named. It needs the
certificates in `secrets/nginx/`.

```powershell
docker compose -f .\compose.develop.yml up -d --build nginx_nuki webapp_nuki
```

### Dev container (VS Code)

`.devcontainer/` opens the checkout at `/workspace` in the `dev` image, with `apps/` and
`core/` also mounted over `/app/apps` and `/app/core`, set up for nuki (`APP=nuki`, the nuki
dev env file). Start the app inside with `/app/start.sh --dev`: <http://localhost:8040/app/nuki/>.

## Current Working State (2026-06-23)

Validated working setup:

- backend containers up: `webapp-monitoringdb-dev`, `mdb-nginx-service`, `mdb-timescaledb-dev`, `mdb-adminer-dev`
- frontend container up: `webapp-nuki`
- production dump restored into local TimescaleDB using backend restore script
- frontend app reachable and loading data against local backend DB

Reachable URLs:

- Frontend Dash apps: <http://localhost:8050/app/nuki/>, <http://localhost:8052/app/tsp/>
- Backend admin direct: <http://localhost:8099/admin/>
- Backend admin via nginx: <http://localhost:8081/mdb/admin/>
- Adminer: <http://localhost:8080>

Important routing notes:

- backend root on `8099` does not provide a landing page; use `/admin/`
- backend nginx route is prefixed with `/mdb/`
- the Dash apps are mounted at `/app/nuki/` and `/app/tsp/`

## Stop / Down Workflow

Stop or remove the backend stack from the backend repo.

```powershell
docker compose -f .\compose.develop.yml stop     # stop (keep containers)
docker compose -f .\compose.develop.yml down     # remove
```

Containers started before the merge (project `nuki`, from `compose.develop.yml` +
`compose.develop.local.yml`) are not part of project `webapp_dev`; remove them once with
`docker rm -f webapp-nuki` (or `docker compose --project-name nuki down` from a checkout
before the merge), since the new `webapp-nuki` uses the same container name and port.

## Env Files

Frontend local env file (local-only, gitignored, never committed):
- `secrets/webapp_nuki.dev.env` (template `webapp_nuki.env.example`): mounted read-only at
  `/app/apps/nuki/secrets/.env.development` (nuki reads `apps/nuki/secrets/.env.$APP_ENV`,
  `APP_ENV=development`). Docker creates the mount point `apps/nuki/secrets/` in the
  checkout; it is ignored by `.gitignore` and `.dockerignore`.

tsp's settings come from `environment:` in `compose.develop.yml` (template
`webapp_grl_tsp.env.example`; defaults apply to the rest), plus the optional local file
`secrets/webapp_grl_tsp.dev.env` (gitignored; `environment:` wins over it).

The station map (tab page) needs a Dataforsyningen token: `DATAFORSYNINGEN_TOKEN=<token>` in
`secrets/webapp_nuki.dev.env` (and `secrets/webapp_nuki.dev-prodapi.env`) for nuki and in
`secrets/webapp_grl_tsp.dev.env` for tsp. Without it the pages show the station header without
the map. The map shows stations that have a location in the metadata: the API gives it from
monitoring_db 2026.12 (PLAN_metadata-locations there).

`compose.develop.local.yml` and `compose.develop.tsp.yml` were merged into
`compose.develop.yml` (2026-12, repo merge). The local override only re-mounted the same env
file and is no longer needed.

## Git Workflow in Shared Workspace

Treat each repository independently:

1. Create/switch branch in each repo separately.
2. Commit in each repo separately.
3. Keep commit messages aligned when implementing cross-repo changes.

Suggested branch pattern:
- `develop/<topic>`

## Branch / Commit Checklist

Use this sequence before and after each cross-repo change.

1. Confirm active branch in both repos is the same topic branch (for example `develop/cross-repo-dev-path`).
2. Run status in each repo and review changed files before staging.
3. Stage and commit backend and frontend separately.
4. Keep commit messages aligned across repos for the same feature.
5. Push both branches before opening PRs.

Example commit style:
- Backend: `dev-path: prepare backend local stack compatibility`
- Frontend: `dev-path: add local compose override for db env`

## Ongoing Change Log (append entries)

- 2026-06-23: Added local override path using `compose.develop.local.yml` to preserve base compose behavior.
- 2026-06-23: Added frontend local env files with `.dev` naming for local DB and app settings.
- 2026-06-23: Added backend Bash dump script at `scripts/db/dump_postgres.sh` for full DB backups from env settings.
- 2026-06-23: Added restore workflow in `scripts/db/restore_postgres.sh` that recreates DB from `template0`, pins Timescale extension version from `compose.pins.env`, and restores production dump into local DB.
- 2026-06-23: Verified live local endpoints for backend and frontend stacks.
- 2026-12-12: Repo merge: one `compose.develop.yml` (project `webapp_dev`) for nuki (8050) and tsp (8052) from one `dev` image; `compose.develop.local.yml` and `compose.develop.tsp.yml` removed; `.devcontainer/` moved to the `apps/`, `core/` layout.
