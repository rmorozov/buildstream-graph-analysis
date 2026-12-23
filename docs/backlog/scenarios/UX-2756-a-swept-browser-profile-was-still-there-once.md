# UX-2756: a swept browser profile was still there, once

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward, main's CI at `23abf5194`, test (3.14), 2026-12-23 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_swept_profile_is_gone_whatever_still_writes.py`, `tests/unit/test_a_killed_browser_does_not_outlive_the_worker.py`

## Motivation

`browser._sweep_stale` kills a dead worker's Chrome, waits up to 2 s for its pids and removes its profile. In job 158473078943 the
profile was still there after the sweep (`[True]`, the reused browser): `1 failed, 22976 passed`. One sighting.

It was not reproduced: ten loops at once on 4 cores launched, killed and swept 311 browsers and left none, with no `rmtree` error.
`rmtree` runs with `ignore_errors`, so the job says nothing about why. Two candidates, neither shown:

- a process of Chrome's group whose command line does not name the profile is killed but not waited for, and writes as `rmtree` runs;
- the 2 s wait ends on a loaded runner with a pid still there.

## Decomposition

surfaces: `tests/browser.py`
input classes: every process gone before the removal; one still writing during it
guards: a profile that is written to while it is swept

## Required Fix

The sweep removes the profile whatever a dying Chrome still writes, inside its bound, or says what stopped it.

## Out of Scope

The product: only the tests start this browser.

## Acceptance Test

A profile with a killed process still writing into it is gone after one sweep.

## Outcome (round 279, 2026-12-23) — 🟢 Done

**Premise:** held as a gap, still not reproduced as a cause: the job's log cannot say which of the two candidates it was, so both are closed.

### The gap, measured

```text
$ PYTHONPATH=. python -m pytest -q -n0 tests/unit/test_a_swept_profile_is_gone_whatever_still_writes.py   # main's tests/browser.py
4 failed
```

The sweep waited only for processes whose command line names the profile, removed it once, and ignored every error.

### After

```text
4 passed in 0.79s
```

The sweep waits for every live process of the groups it killed, repeats the removal while something still writes, and shares one 2 s
bound between the two. A profile still there at the end is a warning with the error and the pids that were alive.

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| A1 | the wait forgets the group | `test_the_removal_waits_for_the_whole_group` |
| A2 | one removal only | `test_a_profile_written_to_while_it_is_removed_is_gone`, `test_a_removal_that_raises_is_tried_again` |
| A3 | the leftover is not said | `test_a_profile_that_stays_is_said_with_its_reason` |

### Deviation from the Required Fix

None. The late writer is played by the test, since no real Chrome was caught doing it.

### Codex review

One finding on `5964846bf`, right and fixed: `test_the_removal_waits_for_the_whole_group` could read its child before the child's
exec, while it still carried the shell's command line. It now waits for the leader alone to name the profile, inside the cleanup's
`try`: 25 runs of 25 pass beside 8 busy loops on 4 cores.
