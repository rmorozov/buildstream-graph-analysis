# UX-4181: a red on main that the same code did not have is not filed as unstable

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4101 | **Found by:** the retro of 2026-12-28, proposal 2; Ruslan's choice of the batch, 2026-12-28 | **Serves:** the merge steward | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_red_the_same_code_did_not_have_is_filed_as_unstable.py`

**Raises:** `tools/dev_red_ledger.py`, `tools/dev_shard.py`, `tests/conftest.py`, `tools/dev_junit_tail.py`

## Motivation

15 of the 26 red runs of main in the week to 2026-12-28 were on a tree that the pull request had tested green (`retro-2026-12-28.md`). Each was found to be a flake by hand, and the sighting written down by hand
or not at all: `UX-3750` names the rows of a red file, and nothing adds the run to them.

## Decomposition

surfaces: `tools/dev_red_ledger.py`, `tools/dev_junit_tail.py`, `.github/workflows/ci.yml` (`red-ledger-adopt`, `bst-tests`)
inputs: the same tree and another; a job the pull request ran and one it did not; a test skipped there; a job run again, green and red; no pull request
track: judgement: what counts as the same code

## Required Fix

A test that is red on main and green on the same code is recorded with its run, without a person. A red that nothing explains is not called a flake.

## Decision

Route:     the ledger of `UX-1125`, one entry `{file, sha, round, run, unstable}`; written by its own job, on a green main as before, which looks back at main's last reds
Rejected:  the job on a red main, at once: no job that writes records runs after a red suite (`UX-1115`), and a red job run again to green starts it anyway | the retro's tree comparison alone: 9 of its 15 failed only in a job the pull request does not run, and a fault of one Python looks the same (main's 3.9 cell was red for weeks) | the flake ledger, whose third entry reds main by itself | a commit to the task file from CI: a lane writes only its own round's files (`UX-2413`)
Invariant: none

## Out of Scope

Running a red test again by itself. Closing or opening a row by itself.

## Acceptance Test

Given main's report with a red test and the pull request's with it green in the same job on the same tree, the file is recorded as unstable; and likewise when the job is green run again. With another tree, or in a
job the pull request did not run, it is not. Mutations: any tree, any job.

## Outcome (round 346, 2026-12-28) — 🟢 Done

**Premise:** held in part: an equal tree is not enough. The pull request runs Python 3.12 and part of the bst jobs, so for the others the evidence is the job run again, which the steward does anyway.

`dev_red_ledger.py --from-main` takes main's last twelve runs that were red, cut short or run again, and compares each red test with the same job, run again or on the pull request. It writes the entry, says so in the run, and names each red that nothing explains.
`--unstable` lists what is recorded, with the open rows of each file or `NO OPEN ROW`; the next red of that file names the earlier runs beside its rows. An unstable red is no catch for `dev_guard_prices`.
Each report names the git tree its tests ran on, and that is what is compared.
`bst-tests` kept no report that another job could read. It keeps two now: the pinned tier's, which the next step wrote over, and that step's. `test` keeps the root cells' beside the suite's.

### After

`python3 tools/dev_red_ledger.py --unstable` on a ledger with one entry, the crash of `UX-4180`, which CI would have written when the job was run again:

```text
tests/unit/test_a_wrapped_make_ends_as_it_does_with_no_pool.py - 1 time(s), open: UX-4180
    run 52271133577 at acd1462e9: green in 3.11, run again
```

That run's two reports are both listed by GitHub under `junit-3.11`, 10:59 and 12:05. It is among the twelve, so CI writes this entry itself on the first green push after the merge.

### Mutations verified red and reverted (16)

| # | mutation | reddened |
|---|---|---|
| U1 | any tree is the same code | 2 failed, 23 passed |
| U2 | any job compares | 4 failed, 21 passed |
| U3 | a skipped test is a green one | 1 failed, 24 passed |
| U4 | the job run again is not read | 1 failed, 24 passed |
| U5 | the newest report first | 1 failed, 24 passed |
| U6 | an unstable red is a catch | 1 failed, 24 passed |
| U7 | an entry each time the job runs | 2 failed, 23 passed |
| U8 | a job run again is not looked at | 1 failed, 24 passed |
| U9 | the bst jobs share one report name | 1 failed, 24 passed |
| U10 | the next red's log does not name the runs | 1 failed, 24 passed |
| U11 | CI does not read main | 1 failed, 24 passed |
| U12 | a report does not name its tree | 1 failed, 24 passed |
| U13 | one part's tree is enough | 1 failed, 24 passed |
| U14 | the tier's report has the next one's name | 1 failed, 24 passed |
| U15 | one report of an artifact alone | 1 failed, 24 passed |
| U16 | the root cells' report is not kept | 1 failed, 24 passed |

### Deviation

The first form ran the job on a red main, and `test_no_records_writer_runs_on_a_red_suite.py` was red for it on the pull request (5 failed). The guard stands as it was.
The second compared main's tree with the pull request's head. The outside review found that a run tests the head merged with the base of that moment, so a green one may be of other code. Reports made before this say no tree and are no evidence. It found the lost reports of the pinned tier and of the root cells too; a guard holds that every report a job writes is kept.
