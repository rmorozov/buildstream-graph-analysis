# UX-2759: a CI job has no time limit of its own

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward, main's CI at `a3c2c979e`, 2026-12-23 | **Serves:** a session waiting for a runner | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_ci_job_ends_by_a_limit_of_its_own.py`, `tests/unit/test_a_job_that_runs_the_suite_lets_it_unshare.py`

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

## Outcome (round 279, 2026-12-23) — 🟢 Done

**Premise:** held. The stopped job's last line of output is 15:48:44Z, inside `apt-get update`, with
`azure.archive.ubuntu.com` already ignored for four indexes; the next line is the cancel at 17:48:36Z.

### The gap, measured

Slowest passing job in minutes, over main's 25 newest push runs and 30 green pull request runs (GitHub's jobs API), beside the
limit it now states. Jobs under 5 minutes state 5 to 25.

```text
job                 slowest   limit      job                 slowest   limit
bst-tests              79.7     150      new-tests              15.5      45
test                   52.4     120      suite                  14.3      45
bst-examples           35.6      75      docs-lane               6.7      20
timing (timing.yml)    38.2      90      codeql (quality.yml)    2.5      30
```

A slow mirror is ordinary, so a short limit alone would red green runs. The install steps of those 30 pull request runs:

```text
examples job  Install bubblewrap                      median 9 s   803 s, 297 s, 261 s
bst-tests     Install bubblewrap and a C toolchain    median 10 s  195 s, 173 s
```

### After

Every job in every workflow states `timeout-minutes`. The seven installs in `ci.yml` and `timing.yml` go through `tools/ci_apt.sh`:
three tries of 240 s, each killed with all it started, in a step limited to 15 minutes. The two-hour stall costs one try.

```text
$ python -m pytest -q -n0 tests/unit/test_a_ci_job_ends_by_a_limit_of_its_own.py tests/unit/test_a_job_that_runs_the_suite_lets_it_unshare.py
9 passed
```

### Mutations verified red and reverted (8)

| # | mutation | reddened |
|---|---|---|
| A1 | `bst-tests` loses its limit | `test_every_job_states_its_limit` |
| A2 | a raw `apt-get install` returns | `test_a_package_install_goes_through_the_bounded_one` |
| A3 | an install step loses its limit | `test_an_install_step_outlasts_its_tries_and_not_its_job` |
| A4 | a try of 300 s, past the step's limit | the same |
| A5 | the try has no bound | `test_a_stalled_mirror_costs_one_try` |
| A6 | one try only | the same, and `test_a_mirror_that_never_answers_reds_the_step` |
| A7 | the last failure exits 0 | `test_a_mirror_that_never_answers_reds_the_step` |
| A8 | the daily job ends before the small tier's own bound | `test_the_daily_small_tier_reaches_its_own_bound_before_the_jobs` |

### Deviation from the Required Fix

Wider by three workflows: `quality.yml`, `mutation.yml` and `dependabot-lock.yml` had no limits either. `mutation.yml` states the
runner's own 360 minutes, because its last run was cut there (`UX-3140`). `real-project-capture.yml` and `codspeed-probe.yml`
already limit their jobs and keep their own `apt-get`.
