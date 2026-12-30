# UX-4487: the overcommitted windows of a whole build are its first twelve minutes

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4481, UX-4482 | **Found by:** the review of the new two-plane page, 2026-12-30, chosen by the owner | **Serves:** R1, R3, R5 | **Topic:** viewer | **Area:** bga/utilisation | **Shape:** mechanical | **Reading:** container

**Raises:** `bga/analyzer.py`, `bga/ingest/models.py`, `bga/schemas.py`, `bga/utilisation/envelope.py` - the published row becomes a stretch: joining samples that touch is new code.
**Guard:** `tests/unit/test_the_cores_were_or_were_not_binding.py`, `tests/unit/test_the_build_is_drawn_over_time.py`

## Motivation

`overcommitted_intervals` has a row a sample, ranked by cores busy and capped at 40. On a build overcommitted for 91.8% of 1 h 42 min that is 2,812 samples. All 40 rows tie at 4.0 of 4 cores, so the table
is the earliest 40, from 194 s to 675 s. The idle table has 40 of 231. The two are 6,037 px of the page, 19,896 on a phone, and nothing draws when either happened.

## Decomposition

surfaces: `_table` in `bga/utilisation/envelope.py`, `_INTERVAL_COLUMNS`' two sections in `bga/schemas.py`, `lanes` in `bga/viewer/drawings.js`, `bga/viewer/sections.js`, styleguide §2d and §3n
inputs: samples that touch, that do not, that swapped; more stretches than the cap; no host series; a build with neither kind
track: mechanical

## Required Fix

In `bga/utilisation/envelope.py` samples that touch are one stretch, with their time, their mean load and cores, and the core-seconds they lost. Idle stretches rank by those, overcommitted ones by length. One that
swapped is apart, since `swap-observed` reads its span there. The machine chapter draws both kinds under the busy cores (`bga/viewer/sections.js`).

## Out of Scope

What counts as idle or overcommitted. The names of the two keys.

## Acceptance Test

`tests/unit/test_the_cores_were_or_were_not_binding.py`: 1,200 samples past the cores with one inside them are two stretches. Mutation: a row a sample.

## Outcome (round 362, 2026-12-30) — 🟢 Done

```text
                          samples   rows before   stretches
131 built, idle               231            40          19
131 built, overcommitted    2,812            40           4      the longest 5,548 s, from 590 s on
43 built, idle                197            40          27
43 built, overcommitted     1,048            40           2
```

| mutation | reddened |
|---|---|
| a row a sample | `test_a_long_stretch_is_one_row_and_says_when_it_ended` and six more |
| a stretch that swapped joined to one that did not | `test_a_stretch_that_swapped_is_apart` |
| the smallest kept under the cap | `test_the_table_is_capped_and_the_cap_is_the_worst_rows` |
| marks placed from the start of the run | `test_the_machine_chapter_draws_when_a_core_was_idle` |
| an older analysis read as stretches | `test_a_stretch_is_named_only_where_the_analysis_counts_them` |
| the longest of a cut table called the longest | the same |
| one of two longest called the longest | the same |
| the swap finding read off the cut table; a stretch asked as one window, for the ready and for the waiting; the swapped samples cut at forty, and at four pages | `test_a_short_swap_is_a_finding_beside_forty_longer_stretches`; `test_a_wait_in_part_of_a_stretch_is_kept` |
| the stretches counted as samples; counted after the cap | `test_the_same_window_with_work_in_it_is`; `test_the_table_is_capped_and_the_cap_is_the_worst_rows` |

The acceptance test, and the drawing's own file beside it:

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_the_cores_were_or_were_not_binding.py tests/unit/test_the_build_is_drawn_over_time.py
45 passed in 4.04s
```

The review found the longest stretch read off a table cut at 40 rows and ranked by lost core-seconds. A cut table now says "the
longest of the 40 listed", the drawing "40 drawn" and the fold "the 40 costliest of 57 stretches".

A second review found `build_over_time` the wrong mark: round 361's analyses have it and list samples. The envelope publishes
`underutilized_stretches` and `overcommitted_stretches`, counted before the cap, and the page names a stretch only where they are.

A third review found the merge losing facts: a swapped stretch cut from the table took `swap-observed` with it, and a task ready through part of
a stretch was gone from `ready_not_dispatched`. The comparison with `main` on 30 runs is in `docs/audits/round-362.md`.

**Deviation from the Required Fix:** two counts are published that it did not ask for. The keys and their columns are the same; their rows are fewer and longer, and a row can name every element of a long stretch.
