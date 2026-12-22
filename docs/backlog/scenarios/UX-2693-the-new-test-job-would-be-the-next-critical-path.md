# UX-2693: the new-test job would be the next critical path

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan's thread "Speed up our quality gate", 2026-12-22 | **Serves:** every pull request that adds a test | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_pull_requests_new_tests_meet_load_and_the_floor.py`

## Motivation

`new-tests` repeats the diff's tests up to 30 times or 20 min on one runner. In 20 logged runs from 2026-12-20 it hit
the 20 min deadline in 13. Its two reds came at run 8 (429 s) and run 6 (1,109 s), so fewer repeats would lose catches.

## Decomposition

surfaces: `.github/workflows/ci.yml` (`new-tests`)
inputs: a wide diff whose one run takes three minutes
gap: the repeats are independent and run in series
track: judgement

## Required Fix

Three runners take 10 repeats or 7 min each: 30 repeats and 21 min in total, a third of the wall.

## Out of Scope

The selection, the burners and the floor Python.

## Acceptance Test

The hosts times the repeats, and times the deadline, are at least the tool's own defaults; the job's wall is pasted.

## Outcome (round 252, 2026-12-22) — 🟢 Done

**Premise:** held.

### After

Three hosts, 10 repeats or 7 min each. On #457, whose diff holds 13 test files, the three took 7.6 to 7.9 min and ran 6, 8 and 8
green repeats before the deadline, against a 14.9 min median for the one host.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| R1 | one host of three | `test_a_pull_requests_new_tests_meet_load_and_the_floor.py` |

### Deviation from the Required Fix

None. A red that needs more than ten runs' state on one host is no longer reachable; the window's two came at runs 6 and 8.
