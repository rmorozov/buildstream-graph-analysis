# UX-2757: the daily single-process small tier meets its hang bound

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward, `timing.yml` at `cdebc236c`, single-process (3.14), 2026-12-23 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_tiers_are_a_partition.py`, `tests/unit/test_the_small_tier_stays_under_half_its_bound.py`

## Motivation

`UX-2691` moved the small tier's single-process run to a daily workflow. On its first day there, job 158552475115 was stopped at 3600 s,
at 74%, still passing: `Process completed with exit code 124`. The other three Pythons ended after 56 to 59 minutes, setup included. The
bound (`SMALL_TIER_BACKSTOP_1P_S`) is meant to catch a hang; it was 3.5 times the 1036 s measured when it was set (`UX-1752`).

The longest silences in that log, each one line of dots or less, stand beside these files:

```text
254 s  test_a_makes_own_width_is_a_ceiling_inside_the_pool.py
246 s  test_a_make_that_mints_its_own_pool_is_fed_from_ours.py
236 s  test_a_descriptor_the_trust_rule_refuses_is_never_a_pool.py
122 s  test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py
117 s  test_a_minted_pools_books_hold_under_every_fault.py
105 s  test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py
104 s  test_the_escape_reader_folds_finished_subtrees.py
```

## Decomposition

surfaces: `tests/tiers.py`, `.github/workflows/timing.yml`
input classes: a file whose seconds are a larger tier's; a true hang
guards: the declared tier against the measured seconds; the bound against the tier's sum

## Required Fix

Files that run real makes for minutes leave the small tier, and the bound is again a few times what the tier takes.

## Out of Scope

Raising the bound alone: the daily run would grow into it again.

## Acceptance Test

The daily run is green on all four Pythons, in under half its bound.

## Outcome (round 279, 2026-12-23) — 🟢 Done

**Premise:** held. 37 of the tier's 860 files were 3687 s of its 4449 s on CI's own record, most of them jobserver, lab or census
guards that joined the small tier by default.

### The gap, measured

```text
$ python tools/dev_small_tier.py          # before the move, 3600 s bound
small tier: 860 files, 4449s on CI's record; half the 3600s bound is 1800s
```

### After

33 files are listed `LARGE` with CI's seconds and four `MEDIUM`, timed alone under the 15 s floor. The bound is 2400 s.
`workflow_dispatch` runs of `timing.yml` on this branch, the step's seconds:

```text
run            head         3.11   3.12   3.13   3.14
51424837608    44d1f1808     612    764    783    565   red: this round's document was missing, one test on each
51430878525    478680133     545    719    657    555   green, 15178 passed on each
```

The slowest is 783 s, a third of the bound. `timing.yml` now runs `tools/dev_small_tier.py` daily: it reds when the tier's sum on
CI's record passes half the bound, and names each file past the large floor.

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| A1 | the tier may use the whole bound | `test_a_tier_past_half_the_bound_names_its_large_files` |
| A2 | listed files are summed | `test_only_files_the_default_tier_runs_are_summed` |
| A3 | a removed file is summed | the same |
| A4 | the daily step may fail quietly | `test_the_daily_workflow_asks` |

### Deviation from the Required Fix

171 files between 1 s and 15 s stay small: 648 s on CI's record, and the tier fits without moving them. Two clauses of
`test_a_slow_file_says_which_file.py` assumed the first `LARGE` file is under 300 s and that file itself is small; both now read
the lists.
