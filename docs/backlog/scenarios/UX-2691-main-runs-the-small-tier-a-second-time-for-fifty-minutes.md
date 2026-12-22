# UX-2691: main runs the small tier a second time, for fifty minutes, on every push

**Priority:** Medium | **Status:** 🟡 In Progress | **Depends on:** — | **Found by:** Ruslan's thread "Speed up our quality gate", 2026-12-22 | **Serves:** whoever waits for main before a catch-up | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_tiers_are_a_partition.py`

## Motivation

`Test (small tier, single process)` runs after the suite in all four push cells: 48 to 56 min each on 2026-12-21 and
12-22, so a push to main reads in 84 to 99 min and spends about 200 runner-minutes on it. In 28 push runs from
2026-12-11 it failed once (`80d0c0ef3`), on a test's own cgroup probe. No run found an ordering assumption, its purpose.

## Decomposition

surfaces: `.github/workflows/ci.yml`, `.github/workflows/timing.yml`
inputs: the four Pythons; the hang backstop in `tests/tiers.py`
gap: the check is worth a day's latency, not an hour of every push
track: judgement

## Required Fix

The step moves to `timing.yml`, daily, on all four Pythons, with its backstop.

## Out of Scope

The parallel suite on push, which stays on four Pythons.

## Acceptance Test

No step of `ci.yml` runs `make test-small`; the daily workflow does, and its timeout equals the declared constant.
