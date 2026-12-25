# UX-3710: the small tier takes 1721 s on CI's record, past half its bound

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the daily `timing.yml` run on main `c6c5adabb`, job 160075208697, 2026-12-25 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_small_tier_stays_under_half_its_bound.py`

## Motivation

```text
$ python tools/dev_small_tier.py
small tier: 915 files, 1721s on CI's record; half the 2400s bound is 1200s
```

All 27,606 tests passed; the step after them failed. Files that build with real makes joined the small tier by default, as before `UX-2757`.

## Decomposition

surfaces: `tests/tiers.py`
track: mechanical

## Required Fix

The files past the large floor, on CI's record and alone, are listed `LARGE`, until the tier is under its half with room.

## Out of Scope

A tier for new files other than small. The drift of `test_the_view_parses_nothing.py` in the same run, 18.4 s against 10.9 s: see the Outcome.

## Acceptance Test

`python tools/dev_small_tier.py` exits 0.

## Outcome (round 319, 2026-12-25)

**Premise:** held. Nine files moved; alone, with one process, they take 17.0 s to 187.0 s here:

```text
$ python3 -m pytest -q -p no:xdist FILE                          alone    CI's record
test_a_capture_reports_its_own_build.py                         187.0 s   197.5 s
test_a_bst_a_script_runs_by_its_path_stops_cleanly.py           171.6 s   173.7 s
test_a_stalled_reader_costs_a_stop_a_bound.py                    67.3 s    68.3 s
test_a_make_read_as_j1_runs_one_job.py                           51.1 s    50.1 s
test_the_changed_elements_are_judged_by_themselves.py            19.4 s    44.9 s
test_a_wrapped_make_ends_as_it_does_with_no_pool.py              28.8 s    29.8 s
test_a_python_builds_tools_join_the_pool.py                      20.1 s    26.9 s
test_blast_reads_the_files_where_bst_is_missing.py               17.0 s    22.7 s
test_every_printed_next_step_runs.py                             21.2 s    22.2 s
$ python tools/dev_small_tier.py
small tier: 906 files, 1084s on CI's record; half the 2400s bound is 1200s
```

| # | mutation | reddened |
|---|---|---|
| M1 | the nine entries taken out | `dev_small_tier.py` exits 1, as in the daily run |

`test_the_view_parses_nothing.py` is the runner's: alone, three times each, it takes 4.7 s, 4.9 s and 9.3 s before the day's changes to `bga/viewer/`
(`3a3259d14^`) and 4.4 s to 4.6 s at `c6c5adabb`. CI's own five samples run from 7.4 s to 11.9 s.
