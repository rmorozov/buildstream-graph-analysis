# UX-4360: the test suite is the pull request's longest job

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 355, the job times of 10 pull request runs, 2026-12-29 | **Serves:** every lane's push-to-green cycle | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_sharded_suite_runs_every_file_once.py`

## Motivation

`UX-2696` names `bst-examples` as the longest job. Read again on 10 green pull request runs of 28 and 29 December, the four shares of the suite are longer, and `test` waits for them:

```text
job            start   duration (median, max)   end (minutes after the run began)
suite (1)       0.6    13.8  16.3               14.9
suite (2)       0.6    14.3  15.9               15.1
suite (3)       0.6    12.7  16.2               13.2
suite (4)       0.6    13.2  16.1               13.4
bst-examples    1.4    12.9  18.1               14.2
test (3.12)    16.7     2.1   2.5               18.7
gate           18.9     0.1   0.1               19.0
```

The setup of a share takes about 30 s and its tests 770 s, so splitting further costs little. The record holds 11,999 s of tests: 3,000 s for each of four shares, 2,000 s for each of six.

## Required Fix

Six shares instead of four, one count for the plan and the merge.

## Out of Scope

Which tests run; the runs on `main`, which have no shares.

## Acceptance Test

`dev_shard.py --merge` accepts the six reports on this row's own pull request, and the wall of the longest share is pasted before and after. Mutation: a merge that expects another count (red).
