# UX-4641: a new test file is in the small tier whatever it costs

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-4640`, 2026-12-31 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_new_file_is_placed_by_its_recorded_seconds.py`

## Motivation

The small tier passed half its bound on 2026-12-25, was a day from it on 2026-12-26, and passed it on 2026-12-31 (`UX-3710`, `UX-3821`, `UX-4640`). Each
time files were moved by hand with the seconds that CI had already recorded.

## Decomposition

surfaces: `tests/tiers.py`, `tests/conftest.py`, `tools/dev_small_tier.py`, `tools/dev_tier_drift.py`
inputs: a listed file; an unlisted one CI has timed, or has not; no record fetched
gap: nothing between a file's recorded seconds and its tier
track: bounded

## Required Fix

A file that no list names is placed by its seconds on CI's record: 15 s and more large, 5 s and more medium, else small. A list is heard first.

**A file CI has not timed yet is small.** The first green run on main records it, and it is placed from the next run on. Until then the 300 s limit per test
is what notices a slow one, and the timing gate prints it as recorded (`UX-503`).

## Out of Scope

The bound, and the entries in the lists: they stay as they are.

## Acceptance Test

Today's tiers do not change. A recorded slow file leaves the small tier with no edit.

## Outcome (round 378, 2026-12-31)

**Premise:** held. No file changes its tier today; the 17,419 small tests are the 17,409 of before and this row's ten:

```text
$ python3 -m pytest tests -m small --collect-only -q      17409 before, 17419 after
$ python3 -m pytest tests -m medium --collect-only -q      8210 before,  8210 after
$ python3 -m pytest tests -m large --collect-only -q       6836 before,  6836 after
```

What the tier takes, by where the line stands, and how much of it is files added since `UX-3821`'s record:

```text
$ python3 docs/audits/data/round-378/tier_lines.py 2df72e8bf23274145b7a66a537934a07134dc858 2026-12-26T09:10Z
line     small tier    from new files    files it takes out
5 s      561 s         76 s              0
2 s      274 s         18 s              95
1 s      138 s          7 s              188
```

At 5 s the new files add 76 s in five days, 15 s a day: about six weeks to the 1,200 s line. Before, the tier went from 480 s (`UX-3821`) to 1,203 s
(`UX-4640`) in the same five days, 145 s a day. The daily job then says to lower
`RECORD_FLOOR_S`, and names the ten slowest files. 1 s would hold longer, and would take 188 more files out of the one run that has a single process.

| # | mutation | reddened |
|---|---|---|
| M1, M2 | a file of exactly 5 s, or 15 s, stays a tier lower | `test_an_unlisted_file_goes_where_its_seconds_put_it` |
| M3 | the record is heard before a list | `test_a_list_is_heard_before_the_record` |
| M4 | no record is an error | `test_the_suite_marks_it_so` |
| M5, M6 | the suite, or the drift tool, does not read the record | the same |
| M7 | the daily sum does not read it | `test_the_daily_sum_leaves_out_what_the_record_moved` |
| M8 | twenty files are named | `test_a_tier_past_half_the_bound_names_its_slowest_files` |
