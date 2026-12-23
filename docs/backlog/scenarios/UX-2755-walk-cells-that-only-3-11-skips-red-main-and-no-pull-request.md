# UX-2755: walk cells that only 3.11 skips red main and no pull request

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward, main's CI at `1de9255d7`, test (3.11), 2026-12-23 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_every_skip_reason_is_declared.py`

## Motivation

The check-point walk needs `sys.monitoring`, so its cells skip on Python 3.11, and the skip census bounds how many may. #469 added
92. A pull request runs one Python, not 3.11, so it was green there; on main every test passed and the session still failed:

```text
job 158449840315: 115 tests skipped for one reason ('sys.monitoring is 3.12+; ...') - more than the 31 this suite allows it
22855 passed, 374 skipped     make: *** [Makefile:66: test] Error 1
```

## Decomposition

surfaces: `tests/conftest.py`, `tests/unit/test_every_skip_reason_is_declared.py`
input classes: the cells within the census's bound; past it
guards: the count, taken on the Python a pull request runs

## Required Fix

The census says what 3.11 skips now, and a pull request that outgrows it reds on its own CI.

## Out of Scope

Other reasons only one main job can meet; none has redded main.

## Acceptance Test

The guard is red with the census at 23 and green at the count the 3.11 job printed.

## Outcome (round 257, 2026-12-23)

**Premise:** held; the guard counts the same 115 on 3.13 that the 3.11 job printed.

The census's figure is 115. The guard collects the files that name the reason and gives their count to `census_complaints`, so it
has the 3.11 job's own verdict and headroom.

```text
$ pytest -p no:xdist tests/unit/test_every_skip_reason_is_declared.py
7 passed in 33.09s
```

| # | mutation | reddened |
|---|---|---|
| M1 | the census back at 23 | `test_the_census_allows_what_only_3_11_skips`, 1 of 1 |

Deviation: the guard joins a file the selector always runs; a file of its own would have been the census set's 42nd.
