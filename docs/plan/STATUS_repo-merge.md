# Status: merge webapp_grl_tsp into this repository

Plan: [PLAN_repo-merge.md](PLAN_repo-merge.md). Branch: `agent-repo-merge`.

## Now

T1 done. Next: T2 and T3 together (implementer): new layout, one image, one test entry point.

## Done

- T1 2026-12-11: tsp imported with its history under `apps/tsp/` (git filter-repo, from tsp `develop/main` = `main` = 8fd8a78, the deployed 2026.2); tags `tsp-2026.1`, `tsp-2026.2`; nuki 515 tests pass, tsp's own suite from `apps/tsp` 144 (`293ef15`)

## Open questions

(none)

Answered 2026-12-11: name `webapp_grl_tsp` for repository and image (via GitHub renames, see PLAN Design notes); history with `git-filter-repo` (you install it); first merged release `2027.1`.

## Notes for the next session

- `trumpet.py` is identical in both apps apart from a note (checked 2026-12-11), hence T5. `rawseries.py` differs in ~75 lines and `api_client.py` very much (nuki 1234 lines, tsp 326): those are R20.
- T3 baseline: nuki 515 + tsp 144 = at least 659 tests. tsp's suite runs today with `docker build -t webapp_grl_tsp:import apps/tsp` and `cd apps/tsp && bash tests/run.sh webapp_grl_tsp:import`.
- `git log --follow` works on tsp files back to tsp's first commits (e.g. `apps/tsp/app/trumpet.py`). tsp's commit ids are rewritten: its deployed 8fd8a78 is `ca04260` here.
- git-filter-repo was used for T1 only and has been uninstalled again (2026-12-11). If needed again, install it with conda (`conda install -c conda-forge git-filter-repo`).
- The tsp files use different line endings from nuki's; compare with `diff --strip-trailing-cr`.
