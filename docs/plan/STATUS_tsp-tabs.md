# Status: tsp page with installation tabs (the nuki v3 layout)

Plan: [PLAN_tsp-tabs.md](PLAN_tsp-tabs.md). Branch: `agent-tsp-tabs` (from `agent-repo-merge`).

## Now

T8: your browser check of tsp (and nuki v3) in dev against the production API (both dev apps running, `compose.develop.prodapi.yml`); then the release (your permission for the fast-forward of `develop/main`). Open questions below.

## Done

- T9 2026-12-15: the trumpet fetch ends at the installation's last measurement (KAN-OBO-B: 2 requests, was ~20); `lasts` added to the trumpet request's device fields; 771 tests pass (`7570db8`)
- Follow-up 2026-12-15: one browser emulation for nuki's and tsp's tab page tests, `tests/core/tabpage_browser.py`; 768 tests pass (`be5ea56`). Left: small copies of `text_of`/`components`/callback posting in nuki's test_v3_page, test_v3_download, test_v2_page, test_pages and core's test_tabpage_page
- T7 2026-12-15: review: full suite 768 on a rebuilt image; deploy post-checks look at status codes only (no dtu_sus_web_server change; `MDB_API_MAX_RETRIES` optional); tsp dev on production: 44 stations, routes 200/301; CLAUDE.md and README updated

- T6b 2026-12-15: `compose.develop.prodapi.yml` (dev apps on the production API over the VPN); your env file made; nuki v3 checked by you against production: looks and behaves as expected (`f49c669`)
- T5, T6 2026-12-15 (one run, one commit: same files): tsp tab page at `/app/tsp/`, v1 at `/app/tsp/v1/`; new PageConfig fields (default_period, footer_links, station wording, download_wording; nuki defaults); `Client.station_entry`; tsp fake API reuses nuki's; fixtures trimmed from the production metadata (7 stations); 768 tests pass (`24480b5`)

- T4 2026-12-15: links (`core/tabpage/links.py`), notes in `link-note`; a failed link selects nothing (also on nuki: `?st=NOPE` no longer falls back to the first mast); download card follows `loaded` in Load mode; 737 tests pass (`9aa9d79`)

- T3 2026-12-15: Load button (`load_button=True`) and the query as the loaded state (`core/tabpage/query.py`; Load pushes, tab and nuki mirror replace); tabs follow the loaded station; nuki v3 unchanged plus `?st=`; 710 tests pass (`8ba5729`)

- T2 2026-12-15: nuki v3 framework in `core/tabpage/` (`PageConfig`, `create_app`), nuki v3 = its config; controls/banner in `core/mdb/layout.py`; Bootstrap, style.css, profile.js in `core/assets/` (v2 URLs unchanged; tab page serves them at `<prefix>base/`); logger `nuki.v3` now `core.tabpage`; 680 tests pass (`a2a6d30`)

- T1 2026-12-15: API client, rawseries, join, download, profile, figures, the plain callback helpers (`core/mdb/controls.py`) and their texts (`core/mdb/texts.py`) in `core/mdb/`; `Client` takes plain arguments, nuki maps its settings (`config.client_args`); 670 tests pass (`d1eaca6`)

## Open questions

Answered 2026-12-15:
- Trumpet whole-record fetch: left as is (the trumpet must cover the whole record; KAN-OBO-B has data 1967-1970 only, but the fetch runs to today, so 19 of its ~20 chunks are empty); where to compute it (monitoring_db or page backend) is roadmap R29.
- Production metadata fixtures: kept for now; noted under R24 (check before publishing).
- Shared browser-emulation test module: now (done, `be5ea56`).

## Notes for the next session

- T5/T6 follow-ups (small): the browser emulation is duplicated in `tests/tsp/unit/tabpage_browser.py` and nuki's `test_v3_load.py` (move to a shared test module); `tests/tsp/fake_api.py` imports nuki's by path; core client logger names still `nuki.v2.*`; `data.parse_request` mast wording; tsp download budget 75 s (default).

- T3 open points: the station download card follows the dropdown, not the loaded station (fix in T4 for load mode); after a replaceState, `dcc.Location` keeps a stale `search`, so back/forward to an entry equal to it would not reload (rare; check in the browser in T8); `resolution`'s session persistence vs the query not tested; the browser callback order is emulated in the tests (`Page.settle`), not run in a real browser.

- For T7 (review): CLAUDE.md "Code layout" still names `apps/nuki/v2/api_client.py` as nuki's data access (now `core/mdb/api_client.py`); README line 33 (historical note). nuki-specific details left in `core/mdb` on purpose (T1, to keep behaviour identical): `Client`'s `station_pattern` default, logger names `nuki.v2.*`, nuki wording in `core/mdb/texts.py` (`XLSX_TITLE`, "mast", `FIGURE_EMPTY`), `nuki-*` CSS classes in `controls`, the `nuki_` download file prefix: T2/T5 make the ones tsp needs parameters.

- Production metadata checked 2026-12-15 (v1 and v2, read only, `http://192.38.87.126/mdb/api/v1|v2/metadata`; the host name `sus-parcdata02.win.dtu.dk` gets 400 from Django's ALLOWED_HOSTS): all 44 stations in tsp's list have installations, every ground temperature sensor is assigned. The v1 metadata lists every station's `installations` and `previous_identifiers` (used for resolving links).
- QR codes (`C:\thin\02_Code\python_data_processing\borehole_qr_codes\write_qr_codes.py`): `http://permafrost.dtu.dk/sqr?n=<borehole>`; IIS lowercases it on the 301 to https; the target is a placeholder page in DTU's Sitecore (yours to edit). Redirect options discussed: a Sitecore redirect item (test whether it keeps the query), a script on the page (`location.replace(target + location.search)`, may be stripped on save), or an IIS rewrite rule from DTU's web team.
- Your decisions of 2026-12-15: code into `core/`, share as much of nuki v3 as possible; logger dropdown with "All loggers" default; the open tab loads, other tabs on their first visit; cards as nuki v3; Load button kept (wrong picks in a long list); `n` as legacy fallback (station first, then installation), `st` and `in` for direct selection; nuki v3 stays without the Load button (to compare); branch from `agent-repo-merge`.
