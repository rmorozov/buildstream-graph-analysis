# UX-2759: a CI job has no time limit of its own

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward, main's CI at `a3c2c979e`, 2026-12-23 | **Serves:** a session waiting for a runner | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names it

## Motivation

Job 158717476376, `bst-tests (ubuntu-24.04)`, sat in `Install bubblewrap and a C toolchain` from 15:48Z until the steward cancelled its
run at 17:49Z: two hours in one `apt-get`. The same job took 61 and 69 minutes in all on the two merges before it. No job in
`.github/workflows/ci.yml` states `timeout-minutes`, so GitHub's default of 360 minutes holds. The runner was lost to every other pull
request while the queue was the slowest part of a merge.

## Decomposition

surfaces: `.github/workflows/ci.yml`
input classes: a job whose step stops; a slow but moving job
guards: a job without a limit reds

## Required Fix

Every job states a `timeout-minutes` above its slowest recorded time, and the package installs a short one of their own.

## Out of Scope

The daily single-process run's own bound (`UX-2757`).

## Acceptance Test

A guard reads the workflow and reds on a job with no limit; no job of the last ten runs on main took longer than its limit.
