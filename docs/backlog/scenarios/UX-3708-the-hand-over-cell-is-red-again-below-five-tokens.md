# UX-3708: the hand-over cell is red again: the builds held 4 of 7 tokens

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward, main's CI at `c6c5adabb`, bst-tests (ubuntu-26.04), 2026-12-25 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_ready_build_waits_for_the_running_makes.py`

## Motivation

`test_a_make_beside_ready_builds_keeps_its_width[hand-over]`, the cell with no floor, failed in job 160046145912: "the builds held 4 of 7 tokens",
where it needs 5 within about 12 s. `UX-2754` made that cell wait for the climb and closed on 24 green runs, so a longer wait was not the whole answer.
`bst_scheduler.py` and the test are the same at `698d477bb` and `c6c5adabb`, and there the steward's container passed 24 of 24, 8 at a time.
The cause is not known.

## Decomposition

surfaces: `tests/unit/test_a_ready_build_waits_for_the_running_makes.py`; `tools/jobserver/bst_scheduler.py` or the pool if the climb stops for a reason
gap: the failure prints the samples and not who holds the other tokens
track: judgement

## Required Fix

Say why the climb stopped at 4: a make that keeps its tokens, a build that did not ask, or a runner slower than the bound. Fix that one.

## Out of Scope

A lower number, or a longer bound with no cause named.

## Acceptance Test

The cause is reproduced on demand, and the cell is green on it 24 times after the fix.
