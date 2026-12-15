# Status: tsp page with installation tabs (the nuki v3 layout)

Plan: [PLAN_tsp-tabs.md](PLAN_tsp-tabs.md). Branch: `agent-tsp-tabs` (from `agent-repo-merge`).

## Now

Plan approved 2026-12-15. T1 (API client into `core/mdb/`): implementer.

## Done

## Open questions

None.

## Notes for the next session

- Production metadata checked 2026-12-15 (v1 and v2, read only, `http://192.38.87.126/mdb/api/v1|v2/metadata`; the host name `sus-parcdata02.win.dtu.dk` gets 400 from Django's ALLOWED_HOSTS): all 44 stations in tsp's list have installations, every ground temperature sensor is assigned. The v1 metadata lists every station's `installations` and `previous_identifiers` (used for resolving links).
- QR codes (`C:\thin\02_Code\python_data_processing\borehole_qr_codes\write_qr_codes.py`): `http://permafrost.dtu.dk/sqr?n=<borehole>`; IIS lowercases it on the 301 to https; the target is a placeholder page in DTU's Sitecore (yours to edit). Redirect options discussed: a Sitecore redirect item (test whether it keeps the query), a script on the page (`location.replace(target + location.search)`, may be stripped on save), or an IIS rewrite rule from DTU's web team.
- Your decisions of 2026-12-15: code into `core/`, share as much of nuki v3 as possible; logger dropdown with "All loggers" default; the open tab loads, other tabs on their first visit; cards as nuki v3; Load button kept (wrong picks in a long list); `n` as legacy fallback (station first, then installation), `st` and `in` for direct selection; nuki v3 stays without the Load button (to compare); branch from `agent-repo-merge`.
