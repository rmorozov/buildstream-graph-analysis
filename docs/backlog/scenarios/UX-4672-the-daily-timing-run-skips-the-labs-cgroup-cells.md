# UX-4672: the daily timing run skips the lab's cgroup cells

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the daily timing run 53142046948 at `fbcb7fc47`, 2027-01-01, read by the merge steward | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_job_that_runs_the_suite_lets_it_unshare.py`

## Motivation

Every test passes and the job is red, in job 164561796404 of the daily run:

```text
$ gh api repos/<owner>/<repo>/actions/jobs/164561796404/logs | grep 'tests skipped\|passed,'
75 tests skipped for one reason ('no delegated cgroup2 with cgroup.kill here') - more than the 73 this suite allows it (65 measured + 8 headroom)
32248 passed, 340 skipped
```

`ci.yml` runs the suite through `tools/ci_lab_cgroup.sh`, which makes the cgroup these tests need. `timing.yml` runs it without.

## Decomposition

surfaces: `.github/workflows/timing.yml`, the skip census in `tests/conftest.py`
inputs: a job that runs `make test` or a share of it
track: mechanical

## Required Fix

The timing job runs the suite in that cgroup, and the census holds the count as it is now.

## Out of Scope

The lab's cells that need root.

## Acceptance Test

A workflow step that runs the suite outside the cgroup is named. Mutation: the timing job's line without it.

## Outcome (round 381, 2027-01-01) — 🟢 Done

**Premise:** held, from the log of job 164561796404. The census says 75, that job's count; a machine without the cgroup could not finish `make test` green either.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| M3 | the timing job's line without the cgroup | `test_every_job_that_runs_the_suite_gives_the_lab_a_cgroup` |

### Deviation from the Required Fix

None. Not run here: the job itself, which runs daily. Its 75 tests now run, so its suite takes longer by what they take.
