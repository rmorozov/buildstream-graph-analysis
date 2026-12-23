# UX-2757: the daily single-process small tier meets its hang bound

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward, `timing.yml` at `cdebc236c`, single-process (3.14), 2026-12-23 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_tiers_are_a_partition.py`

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
