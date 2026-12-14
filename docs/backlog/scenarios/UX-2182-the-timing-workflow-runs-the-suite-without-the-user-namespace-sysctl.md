# UX-2182: the Timing workflow runs the suite without the user-namespace sysctl

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the 0.7.1 cut reading main's scheduled runs (2026-12-14) | **Serves:** R8 | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_job_that_runs_the_suite_lets_it_unshare.py`

## Motivation

The scheduled Timing run is red on 59e80833 (run 49152497431) and 3098c5c0 with four of the same minted-pool cells on
Python **3.12**, so not UX-2181's cause: `timing.yml` runs `make test` without `ci.yml`'s
`kernel.apparmor_restrict_unprivileged_userns=0` step, and Ubuntu's AppArmor default refuses the walk's user namespace.

## Required Fix

`timing.yml` sets the sysctl before its suite, and a guard holds every workflow job that runs `make test` to set it first.

## Out of Scope

The tier-drift reading Timing produces.

## Acceptance Test

The guard passes on the tree and reds with `timing.yml`'s new step removed (container).

## Outcome (round 220, 2026-12-14) — 🟢 Done

**Premise:** held — Timing's four reds are 3.12 cells on a runner with no sysctl step; `ci.yml`'s test job has it.

### The gap, measured

```text
$ gh api .../actions/jobs/151202376795/logs      # Timing, 59e80833, Python 3.12.16
FAILED ...[4.4.1-no /proc, fifo:] ... [4.3-no /proc, N,N ...] ... [4.4.1-no /proc, N,N ...] ... [no /proc] - AssertionError
$ grep -n apparmor_restrict .github/workflows/timing.yml      # nothing
```

### After

```text
$ python3 -m pytest tests/unit/test_a_job_that_runs_the_suite_lets_it_unshare.py
3 passed in 0.26s
```

`timing.yml` sets `kernel.apparmor_restrict_unprivileged_userns=0` before its suite; the guard reads every workflow's jobs
and finds a `make test` step (not a tier) with no earlier sysctl. ci.yml's `test` and bst-tier jobs already hold.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | `timing.yml`'s new step removed | `test_every_job_that_runs_the_suite_sets_the_sysctl_first`: `{'timing.yml': [('timing', 'Test (with a timing report)')]}` |

### Deviation from the Required Fix

None. The reading on the runner is the next scheduled Timing run after merge.
