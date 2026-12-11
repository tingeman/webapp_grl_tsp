# Status: merge webapp_grl_tsp into this repository

Plan: [PLAN_repo-merge.md](PLAN_repo-merge.md). Branch: `agent-repo-merge` (not created yet).

## Now

Plan drafted 2026-12-11, open questions answered. Waiting for your approval and for `git-filter-repo` to be installed; then T1 (main session).

## Done

## Open questions

(none)

Answered 2026-12-11: name `webapp_grl_tsp` for repository and image (via GitHub renames, see PLAN Design notes); history with `git-filter-repo` (you install it); first merged release `2027.1`.

## Notes for the next session

- `trumpet.py` is identical in both apps apart from a note (checked 2026-12-11), hence T5. `rawseries.py` differs in ~75 lines and `api_client.py` very much (nuki 1234 lines, tsp 326): those are R20.
- tsp's tags `2026.1` and `2026.2` collide with nuki's: import them as `tsp-2026.1`, `tsp-2026.2`.
- The tsp files use different line endings from nuki's; compare with `diff --strip-trailing-cr`.
