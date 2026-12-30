# UX-4360: the test suite is the pull request's longest job

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 355, the job times of 10 pull request runs, 2026-12-29 | **Serves:** every lane's push-to-green cycle | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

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

## Outcome (round 355, 2026-12-30)

Run 52644965936 of this round's pull request (`ce081c552`); `test (3.12)` merged the six reports and passed:

```text
              before, median (longest) of 10 runs   after
the shares    12.7 to 14.3 (16.3) min               8.3 to 11.1 min
their sum     54.1 min                              57.9 min
changes + the longest share + test + gate           13.4 min
the whole run 19.0 min                              18.0 min
```

**The run gained 1 minute and not 5, because it queued.** GitHub gives this account 20 runners at once. From 00:22 to 00:37 between 19 and 22 jobs ran, with three pull requests in CI, and the shares started 1.8 to 3.1 min after the run began, where 0.6 was usual.
The 13.4 min is what the same jobs take with no wait; it was not measured as a run. Work grew by about 4 min of runner time a run, so the split costs a full queue little.

**Mutations**, each red: the merge expects four; the count of a share typed apart from the matrix.

**Deviation:** none.
