# UX-1666: the adaptive borrow width test fails one in six whole-file runs

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's integration of 381+382 and deep breaker on e685ac37 (`flaky.sh`, `loaded.sh`, /mnt/project-files/steward-breaker-2026-12-04/brkc3/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py::test_adaptive_borrows_*` failed with "2: adaptive
held -j2 with three idle tokens" in 1 of 2 and 1 of 6 whole-file `-n auto` runs on the merged tree, 0 of 5 on main;
0 of 20 alone on either tree, 0 of 10 with four CPU burners. The merged file has 228 cases against main's 166 (62 from
round 194). Suspect: concurrent xdist workers in the same file, not isolated.

## Decomposition

surfaces: `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`
guards: whole-file `-n auto`, alone, under CPU burners
gap: the asserted width depends on worker scheduling
track: judgement — isolate the starvation first

## Required Fix

The test reads the width it asserts from the run itself, not from a wall-time window another worker can starve.

## Out of Scope

The adaptive policy.

## Acceptance Test

20 whole-file `-n auto` runs: 0 fail. Mutation: the starvation reproduced deterministically reds the old test.
