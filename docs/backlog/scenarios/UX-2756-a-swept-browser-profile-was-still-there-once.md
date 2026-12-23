# UX-2756: a swept browser profile was still there, once

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward, main's CI at `23abf5194`, test (3.14), 2026-12-23 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_killed_browser_does_not_outlive_the_worker.py`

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
