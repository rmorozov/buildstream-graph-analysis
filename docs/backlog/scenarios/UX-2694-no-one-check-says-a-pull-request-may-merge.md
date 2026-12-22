# UX-2694: no one check says a pull request may merge

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan's thread "Speed up our quality gate", 2026-12-22 | **Serves:** UX-2411, main's branch protection | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_sharded_suite_runs_every_file_once.py`

## Motivation

`main` is unprotected (`gh api .../branches/main --jq .protected` reads false). Protection requires checks by name, and
the names here move with each matrix and skip on a docs-only diff, so a required list goes stale at the next edit.

## Decomposition

surfaces: `.github/workflows/ci.yml`
inputs: a red, cancelled or skipped job; a job added later
gap: nothing states the workflow's verdict as one name
track: judgement

## Required Fix

A `gate` job needs every check job, runs always, and is red on any red or cancelled one.

## Out of Scope

The repository setting, which is Ruslan's (UX-2411); `quality.yml`'s jobs.

## Acceptance Test

A job missing from `needs` reds the guard; the step's own script reds on a red and on a cancelled result.

## Outcome (round 252, 2026-12-22) — 🟢 Done

**Premise:** held.

### After

`gate` needs every check job of `ci.yml`. On #457's first run it was red behind a red `test`; on its second it was green.

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| G1 | `bst-tests` dropped from `needs` | 1 clause |
| G2 | a cancelled job passes | 4 |
| A7 | a pull request may skip `test` | 1 |
| A8 | a push may skip `lint` | 2 |

### Deviation from the Required Fix

The first version passed any skipped job. The advisor named what that hides: an `if:` slip that skips `test` would be
green. A lane now names the jobs it may skip, and the guard reads each lane's skips off the jobs' own `if:`.
