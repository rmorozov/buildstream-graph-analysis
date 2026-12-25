# UX-3390: the observed peak test reads 15 against 16 in a few runs of forty

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the merge steward, 2026-12-24, bst-tests on ubuntu-24.04, job 159759499224; and UX-3182's third phase, once | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py::test_a_makefiles_own_width_under_a_relay_is_an_escape_at_its_observed_peak`

**Flake:** `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`

## Motivation

The test asserts `2 < tools <= row["width_used"] <= 16` and fails with `(15, 16)`: the hook's peak is one under the tool's own.
Alone on 4 cores it failed in 1 of 40 runs at `698d477bb` and in 4 of 40 at `331b4a1c8`, so it is older than the merges between them.

## Decomposition

surfaces: the test; `width_used` of an escape in the tracer; `tools/jobserver`'s peak of a tool log
guards: the test alone, 40 times
gap: two clocks see one job's start and end at different moments, or the hook misses one job; not known which

## Required Fix

Find which one it is from the records of a red run. If a job is missed, the hook's reading is wrong and is fixed there; if the two
logs only order a start and an end differently, the test compares them within what each can see.

## Out of Scope

Any other timing test. Widening the bound without the cause.

## Acceptance Test

The cause is shown on a red run's records; the test passes 200 of 200 alone on 4 cores, and a hook that drops one job of 16 reddens it.
