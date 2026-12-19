# UX-2412: bst-tests runs the whole suite twice more on every pull request

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the workflow review of 2026-12-19 and its advisor pass (Ruslan's thread "Review agentic workflow cost and speed"; doc https://claude.ai/artifact/4Tzjvg2kazhEvMBWofGuou) | **Serves:** every lane's push-to-green cycle | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; `tests/unit/test_the_loop_stays_fast.py` reads the local tiers, not CI's critical path

## Motivation

CI on a pull request took a 47.5 min median over 94 completed runs, 2026-12-06 to 2026-12-19 (22 min after UX-995);
excluding docs-only runs the advisor read 50.5 min. On a code run the jobs are `bst-tests (ubuntu-26.04)` 48 min,
`bst-tests (ubuntu-24.04)` 47 min, `test (3.12)` 39 min: `bst-tests` runs the whole `make test`
with bst present (`UX-784`, `ci.yml`), on two images. The suite grew from 17,066 to 20,866 tests in the same window
(junit counts in the logs, the advisor's reading), so the path grows with every round. Pull requests averaged 3.9 CI
runs each.

## Decomposition

surfaces: `.github/workflows/ci.yml` (`bst-tests`), the skip census that names the tests needing bst
guards: a test that skips without bst and is in no pull-request job; a test that runs three times
gap: the job that exists for the bst-gated tests (about 125, the advisor's count, unverified) re-runs all 20,866
track: judgement

## Required Fix

On a pull request `bst-tests` runs the tests that skip without bst (from the skip census) on both images; the whole
suite with bst present stays on push to main. The critical path becomes `test (3.12)`.

## Out of Scope

Sharding `test (3.12)`; the suite's growth itself; the push run's matrix.

## Acceptance Test

Two pull-request runs on one sha, before and after: the union of test ids run is unchanged, no id runs more than once
per image, and the run's wall is pasted for both. A census entry dropped from the selection reds the job.
