# UX-1997: main 0d2dbe09's 3.12 run reds on `test_adaptive_is_the_default…` once, then passes on re-run

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the merge steward, 2026-12-06 | **Serves:** R4 | **Topic:** guards | **Area:** unassigned | **Shape:** judgement | **Reading:** runner: test

**Guard:** `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`

## Motivation

Main 0d2dbe09's test (3.12) went red on `test_adaptive_is_the_default…` once, and went green on re-run. Found by: the merge steward, 2026-12-06.

## Required Fix

Reproduce under load. Then either make the test wait on the condition it asserts, or name the race in the task file. Never skip the test.

## Out of Scope

Other load-sensitive tests.

## Acceptance Test

20 runs under `stress -c 4` (or 4 parallel `pytest -n 4` runs) give 0 failures, and the fix's mutation reds it.

## Outcome (round 211, 2026-12-07)

**Gap measured.** `UX-1666`'s shape in two siblings it did not reach: `test_adaptive_is_the_default…` and
`test_an_unknown_policy_is_said_and_read_as_adaptive` asserted the width peak `> 2`, a proxy for the borrow. Main's cells
since 2026-12-06: `0d2dbe09` (3.12) and `c2dfb202` (3.11) red on the first, `5219b728` (3.11) on the second. The
`5219b728` message carries the relay's rows: three `acquire` rows of 1 token from one relay pid before the cut, so
`_held_top` is 3 while the peak read 2 - the relay borrowed, make ran one job at a time.

**Close measured.** Both tests read `_held_top(rows) > 1`, as the borrow test does. Here (4 cores, 6 CPU burners): 48
runs of `_build(..., ["-j2"])` with no policy and with `cieling`, `_held_top` 3 in 48 of 48 (peak 4 in 46, 3 in 2);
the old file 0 of 25 red under the same load, so the starvation is CI's and the rows are the witness. Whole file `-n auto`:
254 passed.

| Mutation | Guard |
|---|---|
| `relay_borrows` returns 0 | red: both tests |

Deviation: the Acceptance Test's 20 loaded runs reproduce nothing here; the failing run's own rows replace them, as in `UX-1666`.

