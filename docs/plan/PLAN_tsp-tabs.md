# Plan: tsp page with installation tabs (the nuki v3 layout), Load button and links into the page

Status: **approved (2026-12-15)**. Roadmap: R28 (new), a large step of R20 (nuki's API client and the v3 page framework into `core/`), R15's "deep links to a station or tab"; for the new page also the v2 metadata of R23. Branch: `agent-tsp-tabs` (from `agent-repo-merge`, which is `develop/main` plus the R27 roadmap commit `8882450`).

## Goal

1. `/app/tsp/` shows a new tsp page with nuki v3's layout: the controls, then one tab per installation of the selected station, then a "Recording devices" tab (device health), then the station download below the tabs.
2. Controls: a station dropdown with a search filter, nothing selected at first; a logger dropdown, default "All loggers"; the period; Daily/Full; a **Load** button. No measurement data is fetched until Load is pressed (or a link names a station, goal 4). After that, the open tab fetches its data, and another tab fetches its data when first opened, without another press.
3. The cards are as in nuki v3: a borehole tab has the time series, the profile and the trumpet; a mast tab (or any other kind) has the generic line panels; the Recording devices tab has the device card. "Compare with..." works as in nuki v3.
4. **Links into the page**, on the new tsp page and on nuki v3: `?st=<station>` selects a station, `?in=<installation>` selects its station and opens that installation's tab, and `?n=<identifier>` (the printed QR codes' form, `permafrost.dtu.dk/sqr?n=<borehole>`) is the legacy fallback: a station of that identifier, else an installation. A link loads at once, as if Load had been pressed. Load and the tabs write the current selection into the address bar, so a copied address opens the same view.
5. The current tsp page stays as it is, at `/app/tsp/v1/` (`/app/tsp/v1` redirects there). The two pages link to each other.
6. One implementation of the tab page, in `core/`: nuki v3 (`/app/nuki/v3/`) and the new tsp page both run on it, with only their differences in a page configuration. nuki v3 keeps loading on every control change (no Load button; decided 2026-12-15, to compare the two behaviours). All of nuki's tests still pass.

## Current state

- tsp (`apps/tsp/`): one Dash app at `/app/tsp/` (`app.py:33`), its own Flask server. Controls: borehole and logger (`layout.py:70-95`), period, Load, "Full record" (1960-08-01 to today). Below them: timing, the time series, the trumpet with a year slider and a table. Data: v1 metadata (station list `api_client.stations`, `api_client.py:131`: stations with ground temperature sensors at or below the surface), then `/api/v2/measurements/daily` (or `/raw`) for **one logger** (`callbacks.py:262`).
- nuki v3 (`apps/nuki/v3/`, about 5,500 lines): tabs (`tabs.py`), cards (`cards/`), pure figures (`plots/`), per-tab data loading with a clientside gate (`cards/data.py`). It is built on nuki v2: about 80 names from `v2.api_client`, `v2.callbacks`, `v2.texts`, `v2.layout`, `v2.profile`, `v2.figures`, `v2.join` and `v2.download`, plus v2's assets (Bootstrap, `style.css`, `profile.js`), which it links from `/app/nuki/assets/` (`v3/__init__.py:57-71`). It loads data as soon as a control changes (no Load button) and preselects the first mast. No URL parameters.
- The station model (`v2/api_client.py:981`, `station_model`) comes from the v2 metadata of one station (`Client.metadata_v2`, cached). The v1 metadata (`Client.metadata_v1`, whole database, cached 10 min) lists every station with its `installations` and `previous_identifiers`.
- **Production data, checked 2026-12-15** against the API on data02 (v1 and v2 metadata, read only): all 44 stations in tsp's list have installations (kind `borehole`; the 5 `NUKI-SIS-M*` stations also have a mast, M9 has two boreholes), and every ground temperature sensor at or below the surface is assigned to an installation. 36 of them have health sensors (battery and similar).
- **QR codes, checked 2026-12-15**: `borehole_qr_codes/write_qr_codes.py` encodes `http://permafrost.dtu.dk/sqr?n=<borehole>`. That URL answers 301 to `https://permafrost.dtu.dk/sqr?n=<borehole in lower case>` (IIS lowercases the whole URL, query included), then 200: a placeholder landing page in DTU's Sitecore (2019), which ignores `n`. Of the printed identifiers, most are a station and its borehole installation at once; `SIS2021-01` is an installation of station `GIOS-SIS` and an old identifier of that station; `SIS2019-02`, `SIS2019-03`, `SIS2021-02`, `ILU2021-01`, `ILU2021-03` are not in monitoring_db.
- Settings: nuki has `BACKEND_API_*` (`apps/nuki/config.py`, env file); tsp has `MDB_API_*`, `TSP_*` (`apps/tsp/config.py`, environment).

## Design notes

**Where the code goes (decided 2026-12-15: into `core/`, sharing as much of nuki v3 as possible).** In two moves, so that each can be checked against nuki's tests on its own:

- `core/mdb/`: the API client and what it needs (`api_client`, `rawseries`, `join`, `download`, `profile`, and the helpers of `v2/callbacks.py` and `v2/figures.py` that v3 uses). The client takes its settings as plain arguments (`Client.from_settings` stays in each app as a small adapter for that app's setting names). nuki's v2 page imports them from `core` (its own modules are kept as thin re-exports only where tests or `v0p1_review` need the old names; otherwise imports are changed).
- `core/tabpage/`: nuki v3's `tabs`, `cards/`, `plots/`, `layout`, `callbacks`, its `v3.css` and v2's `profile.js` (a `core/tabpage/assets/` folder that each app's tab page serves under its own prefix). Everything app-specific goes in a `PageConfig` (dataclass) that the app passes to `create_app(server, client, config)`: URL prefix, texts (title, subtitle, footer, banner, badge, `noindex`), the stylesheets to link, the station list (a function: nuki's mast list, tsp's borehole list), `preselect_station` (nuki: the first mast; tsp: none), the default period, `load_button`, and the page links (v1, v2).
- Texts: v3's and v2's texts that the shared code uses move to `core/tabpage/texts.py`; each app overrides the few that differ (title, the station label "Mast" or "Station", footer). The wording of nuki's pages stays word for word.
- CSS class names stay as they are (`nuki-*`, `nuki-v3-*`), and tsp's new page links nuki's `style.css` from `core/tabpage/assets/`. A neutral prefix is cosmetic, so it is left out of this plan.

What differs between nuki v3 and the new tsp page is then only the `PageConfig`; cards, tabs, loading, download, comparison, the Load button and the links are the same code. nuki v3 runs with `load_button=False` (decided 2026-12-15: you compare the two behaviours); its links (`st`, `in`, `n`) then select and load at once, as its controls do.

**The URL is the loaded state.** The controls are a draft; what the tabs show comes from the address bar's query (`dcc.Location`'s `search`), never from the controls directly:

- **Load** writes the controls into the query (`?st=<station>&logger=...&from=YYYY-MM-DD&to=YYYY-MM-DD&res=daily|full`, browser history: one entry per Load) and the page loads from it. Load with an unchanged query fetches nothing (the cache key is unchanged, as a revisit in v3).
- **Opening a tab** writes `in=<installation>` (replacing the history entry, not adding one); the Recording devices tab removes `in`. Opening a tab needs no Load: it shows what was loaded.
- **A control changed after a load**: a note "Settings changed: press Load to show them" above the tabs; the tabs keep the last loaded data; nothing is fetched.
- **A link** (a QR code, a bookmark, the back button): the page parses the query on load (and on each change), sets the controls to it and loads, without a press. Only the station is required; a missing `logger`, `from`, `to`, `res` takes the page's default.
- Parsing the query never writes it back unless it resolved to another form (below), so controls → URL → controls doesn't loop; a test checks that one Load makes one load.
- The station's tabs and the logger list follow the station dropdown at once (one v2 metadata request per station, cached 10 minutes, as in nuki v3); measurement data waits for Load.

**Resolving `st`, `in` and `n`** (`core/tabpage/links.py`, plain functions; from the cached v1 metadata: no extra request). All matching is case-insensitive (the DTU server lowercases the QR query) and accepts old identifiers (`previous_identifiers` of stations and installations).

- `in=X`: the installation X; its station is selected and X's tab opened. With `st` as well, `in` wins if they disagree, with a note.
- `st=X`: the station X, its first enabled tab.
- `n=X` (only when neither `st` nor `in` is given): a station X, with the tab of its installation X if it has one (the printed codes name boreholes; most TSP stations carry their borehole's identifier); else an installation X, as `in=X`.
- Not found: a note "No station or installation 'X'", nothing selected. Found in monitoring_db but not on this page (not in the page's station list, e.g. a TSP borehole on public nuki): "'X' is not shown on this page".
- After resolving, the address bar shows the current form (`?n=qaa2017-03` → `?st=QAA2017-03&in=QAA2017-03`), replacing the history entry: bookmarks get the clean form, the QR codes keep working.

**tsp's controls on the new page.** Station: `dcc.Dropdown` (searchable), tsp's borehole list (`apps/tsp/api_client.stations` rules: stations with ground temperature sensors at or below the surface, from the v1 metadata, cached). Logger: nuki v3's (default "All loggers" when the station has 2 or more). Period: default the last `TSP_DEFAULT_YEARS` hydrological years (as tsp today). Daily/Full: nuki v3's meaning (Full = every measurement for the last year of the tab's data in the period). "Full record" is not on the new page: it clashes with "Full", and the period picker covers it (see Assumptions).

**Routing in tsp.** `apps/tsp/app.py` makes one Flask server with two Dash apps: v1 (today's modules unchanged, prefix `/app/tsp/v1/`) and the new page (prefix `/app/tsp/`). Werkzeug ranks `/app/tsp/v1/...` above the new page's catch-all `/app/tsp/<path:path>` (the same as nuki's `/app/nuki/v3/` next to `/app/nuki/`); `/app/tsp/v1` gets a 301 to `/app/tsp/v1/`. nginx's `location /app/tsp/` (basic auth) covers both, query strings included. tsp's modules stay flat (`app.py`, `layout.py`, ... are the v1 page); the new page is a small module `apps/tsp/tabs_page.py` (the `PageConfig` and the settings adapter).

**Effect on the API** (one Load, All loggers, Daily, the default 10 years, the open tab):

- today on tsp: one logger, `/daily` in chunks of 3 hydrological years, at most 4 in parallel: 4 requests;
- new page: the installation's `/daily` (`installation=`) in the same chunks: 4 requests, with the same cap (`MDB_API_MAX_PARALLEL`, 4) and chunk size (`MDB_API_CHUNK_YEARS`). Per station selection one v2 metadata request for that station (cached 10 min; about 10 KB);
- more than today: the profile card in Full mode also fetches `/daily` for the Full window's days (one year, 1 request); the Recording devices tab, when opened, fetches the picked device's health sensors (filtered, one request per chunk); a "Compare with..." pick fetches the picked series (filtered); a Full-mode zoom refetches `/raw` for the visible window. These are nuki v3's patterns as they are today, at tsp's cap of 4. Nothing is fetched for tabs that are never opened.
- nuki v3: unchanged (no Load button, `load_button=False`).
- Links: a link is one Load. The resolution uses the cached v1 metadata.
- The core client retries on connection errors only (nuki's, after R1: `max_retries`, default 2); tsp's client today does not retry at all. New setting `MDB_API_MAX_RETRIES` (default 2), documented in `webapp_grl_tsp.env.example`.
- v1 and the new page each have their own client (their own metadata cache and parallel cap), so a user who has both pages open could have 8 requests in flight. Acceptable while v1 is kept; when v1 is retired this goes away.

## Assumptions

- The new page replaces tsp's page at `/app/tsp/` straight away, without an "under construction" banner (the page is behind basic auth, and v1 is one click away). The `noindex` tag is kept as in nuki v3.
- nuki v3 without a link keeps preselecting its first mast, and that first selection loads without a press (like a link): the page opens with data, as today.
- "Full record" (1960 to today) is dropped on the new page. Users set the period by hand, or use v1. A "Whole record" button that sets the period to the station's first..last measurement (from the v2 metadata, no 1960 probe) is a possible follow-up (roadmap).
- tsp's timing panel and the trumpet's per-depth table are not on the new page (cards as nuki v3; still on v1).
- The station list also shows the `NUKI-SIS-M*` stations (they have boreholes), as on tsp today; their mast tab shows the generic line panels.
- The tab content, the download and the device card behave exactly as in nuki v3, including its known open points (roadmap R16, R17, R18): they now apply to both pages.
- tsp's `style.css` is used by v1 only; the new page has nuki's look (Bootstrap and `style.css`).
- Query parameter names: `st`, `in`, `n` (decided), and `logger`, `from`, `to`, `res` for the rest of a Load. The v2 page (`/app/nuki/`) and tsp v1 get no URL parameters.
- Test data for tsp's new page: a small subset of the real metadata (stations with a mast and two boreholes, a station whose borehole has another identifier, an old identifier), recorded once with `tests/tsp/fixtures/record.py` (extended) and committed as a fixture. No test needs the network.

## Tasks

### T1. API client and its helpers into `core/mdb/`
- Files: `core/mdb/` (new: `api_client.py`, `rawseries.py`, `join.py`, `download.py`, `profile.py`, and the parts of `v2/callbacks.py` and `v2/figures.py` that v3 uses, as `core/mdb/controls.py` and `core/mdb/figures.py`), `apps/nuki/v2/*` and `apps/nuki/v3/*` (imports), `apps/nuki/config.py` (settings adapter), `tests/core/unit/` (the moved modules' tests), `tests/nuki/unit/*` (imports).
- Acceptance: nuki's v2 and v3 pages behave the same (no change in requests, texts, ids); no module in `core/` imports from `apps/`; tsp untouched.
- Validation: full `tests/run.sh` (the image's layout changes: `core/` grows); the test counts per layer reported before and after (no test lost).
- Agent: implementer
- Deployment impact: none.

### T2. The v3 page framework into `core/tabpage/` with a `PageConfig`
- Files: `core/tabpage/` (new: from `apps/nuki/v3/`: `tabs.py`, `cards/`, `plots/`, `layout.py`, `callbacks.py`, `texts.py`, `assets/` with `v3.css` and `profile.js`, plus nuki's Bootstrap and `style.css`), `apps/nuki/v3/__init__.py` (becomes nuki's `PageConfig` and `create_app` call), `apps/nuki/v2/assets/` (unchanged for v2), tests moved to `tests/core/unit/` where they test the framework, nuki's page tests stay in `tests/nuki/`.
- Acceptance: `/app/nuki/v3/` unchanged for the user (same HTML structure, ids, texts, requests); the app-specific parts are only in `PageConfig` (including `preselect_station` and the station list function); `core/tabpage` has no `nuki` name outside CSS class names and the default texts.
- Validation: full `tests/run.sh`; nuki's smoke check of `/app/nuki/v3/`.
- Agent: implementer
- Deployment impact: none.

### T3. Load button and the URL as the loaded state, in `core/tabpage`
- Files: `core/tabpage/layout.py` (Load button, the "settings changed" note), `callbacks.py` (query → controls and load; Load → query; tab → `in`), `cards/data.py` (requests from the parsed query, not the live controls), `texts.py`; tests in `tests/core/unit/`.
- Acceptance: with `load_button=True`: no measurement request before Load; Load writes the query and fetches the open tab; another tab fetches on its first visit and writes `in`; a control change after a load shows the note and fetches nothing; Load with an unchanged query makes no request; back/forward restore the previous load; one Load makes exactly one load (no loop); the gate's double-load protection still holds. With `load_button=False` (nuki v3) the page loads on every control change as today, and still writes and reads the query (links work).
- Validation: unit tests with the fake API counting requests per scenario above; full suite.
- Agent: implementer
- Deployment impact: none.

### T4. Links: `st`, `in`, `n` in `core/tabpage`
- Files: `core/tabpage/links.py` (new: resolution, plain functions), `callbacks.py` (a link on page load and on query change; the clean form written back), `texts.py` (not found, not on this page, mismatch); `tests/core/unit/test_links.py`; a small metadata fixture with the cases of Design notes.
- Acceptance: the cases of "Resolving" above, each a test: `st`, `in`, `in` with a disagreeing `st`, `n` as station with its borehole tab, `n` as installation (`SIS2021-01` → `GIOS-SIS`), an old identifier, lower case (`n=qaa2017-03`), not found, not on this page; a link loads once without a press; the address bar shows the clean form.
- Validation: unit tests; full suite.
- Agent: implementer
- Deployment impact: none.

### T5. tsp: v1 at `/app/tsp/v1/`, the new page at `/app/tsp/`
- Files: `apps/tsp/app.py` (one Flask server, two Dash apps, the slash redirect), `apps/tsp/tabs_page.py` (new: `PageConfig`, station list from `api_client.stations`, the settings adapter for the core client), `apps/tsp/config.py` (`MDB_API_MAX_RETRIES`), `apps/tsp/texts.py` (link to the new page; v1's title says "previous version"), `webapp_grl_tsp.env.example`.
- Acceptance: `GET /app/tsp/` 200 without any API (healthcheck unchanged); `/app/tsp/v1/` is today's page, unchanged apart from the link; `/app/tsp/v1` 301; the new page's controls, tabs and links as in the Goal; `scripts/start.sh --check-api` unchanged (v1 metadata).
- Validation: full `tests/run.sh`; local dev run (`compose.develop.yml`, tsp at `http://localhost:8052/app/tsp/`) against the local backend if it is running, else say so.
- Agent: implementer
- Deployment impact: none expected (same URL prefix, port, healthcheck, env names; one new optional env variable with a default). Checked again in T7.

### T6. tsp tests: fake API and fixtures for the new page
- Files: `tests/tsp/fake_api.py` (v2 metadata per station, `installation=` on `/daily` and `/raw`, filtered requests), `tests/tsp/fixtures/` (recorded subset, see Assumptions; `record.py` extended), `tests/tsp/unit/test_tabs_page.py`, `tests/tsp/smoke_check.py` (both pages, and a link `?n=`).
- Acceptance: the new page's flows covered: station → tabs; Load → the open tab's data; second tab; Recording devices; a QR-style link; v1 still covered by its existing tests.
- Validation: full `tests/run.sh`.
- Agent: implementer (can run with T5 if the files stay separate; otherwise after it)
- Deployment impact: none.

### T6b. Dev stack against the production API (added 2026-12-15, your request)
- Files: `compose.develop.prodapi.yml` (new: override of `compose.develop.yml`; tsp's `MDB_API_BASE_URL` and nuki's env-file mount point to the production API `http://192.38.87.126/mdb`), `CROSS_REPO_DEV_README.md` (how to use it). **Compose change, flagged here as CLAUDE.md asks**; `compose.develop.yml` itself is unchanged, and nothing in it is used by releases.
- Acceptance: `docker compose -f compose.develop.yml -f compose.develop.prodapi.yml config` shows tsp's URL and nuki's second env file; both dev apps start and show production data in the browser (your check in T8).
- Your one-time step: `secrets/webapp_nuki.dev-prodapi.env` = a copy of `secrets/webapp_nuki.dev.env` with `BACKEND_API_BASE_URL=http://192.38.87.126/mdb` (I don't read or write secrets).
- Effect on the API: manual browsing from one dev worker per app, as one more user of the production API; no automated requests.
- Agent: you (main session)
- Deployment impact: none.

### T7. Review
- Files: none (diff of T1-T6).
- Acceptance: request patterns as in Design notes (checked in the fake API's logs); no secrets, no network in tests; deployment impact confirmed none, or listed for dtu_sus_web_server.
- Validation: full `tests/run.sh`, `bash -n scripts/start.sh`.
- Agent: you (main session)
- Deployment impact: the review states it.

### T8. Your checks and the release
- Local check, with production data (T6b): `docker compose -f compose.develop.yml -f compose.develop.prodapi.yml up -d --build`, or with the local monitoring_db stack: `docker compose -f compose.develop.yml up -d --build`; then `http://localhost:8052/app/tsp/` (new), `http://localhost:8052/app/tsp/?n=qaa2017-03`, `/app/tsp/v1/` (old), and nuki's `http://localhost:8050/app/nuki/v3/` and `/app/nuki/v3/?st=NUKI-SIS-M9`.
- Release as usual: tag on `develop/main` after the fast-forward (your permission), `scripts/build_image.sh` in dtu_sus_web_server, deploy with its playbooks (both apps run the image).
- Agent: you

### T9. Trumpet fetch ends at the installation's last measurement (added 2026-12-15, your decision)
- Why: the trumpet card fetches `/daily` from the installation's first measurement to **today** (`core/tabpage/cards/trumpet.py` `fetch_part`). KAN-OBO-B has data from 1967-09-06 to 1970-08-18 only: about 20 requests in 3-year chunks, 19 of them empty.
- Change: a `last_day` next to `first_day`: the latest last day of the loggers that recorded the installation (their "lasts" entry for the installation from `api_client.station_model`, else their device-wide "last"; only the selected logger when one is selected). The fetch runs `first_day` .. `min(today, last_day)`. If any of those loggers has no last time, the end stays today (as now).
- Effect on the API: fewer requests, never more. KAN-OBO-B: about 20 → 1-2. Stations still recording: unchanged. Same chunking, same parallelism, no new request type.
- Caveat: the metadata's last times are cached for 10 minutes and may lag the data (R18 (a)). For a station still recording, the newest days may be missing from the trumpet until the cache refreshes; Full mode already caps at the same field.
- Files: `core/tabpage/cards/trumpet.py` (and its docstring), tests in `tests/nuki/unit/test_v3_trumpet.py` (end = last day; end = today without a last time; single logger uses its own last day; KAN-OBO-B-like record makes one chunk of requests).
- Acceptance: the tests above; the full suite passes; the trumpet still covers the whole record.
- Validation: full `tests/run.sh` on a rebuilt image; you: KAN-OBO-B in dev against production (the trumpet shows 1967-1970).
- Agent: implementer (after the shared test helper is in).
- Deployment impact: none.

## Out of scope

- The QR redirect at `permafrost.dtu.dk/sqr` (yours, in DTU's Sitecore or by DTU's web team: forward to the app with the query string kept) and its public target: the deployed codes are TSP boreholes, and tsp is behind basic auth, so the target waits for the public tsp app (R21); nuki v3 can serve the NUKI-SIS boreholes once R15 makes it the main nuki page.
- A map entrance to the stations (it will link with `st`/`in`).
- nuki v3 replacing v2 (R15), and v3's open points (R16, R17, R18). URL parameters on the v2 page.
- tsp's station list on the v2 metadata (rest of R23), a shared station list for both apps.
- A "Whole record" button, the timing panel and the trumpet table on the new page (see Assumptions).
- Retiring `/app/tsp/v1/` (later decision; then also remove tsp's own client, figures and trumpet code).
- Neutral CSS class names, the API token (R27), the public tsp app (R21).
