# UX-4683: an element that a stop cut short is counted as cached

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4469 | **Found by:** walk seed 15, finding 1, 2027-01-01 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_stopped_build_is_not_a_failed_one.py`

**Raises:** `tools/bst_extract_run.py`: the count without the cut elements.
**Raises:** `bga/disclosure.py`: the new key is a known one.

## Motivation

A build with an empty cache, stopped by a Ctrl-C while two elements were building:

```text
$ bga analyze RUN
THIS BUILD DID NOT FINISH: ... 2 elements were cut short by the stop and did not fail (lib.bst, slow.bst), 4 built, 2 already cached.
33.3% cache hit ratio (2 cached, 4 rebuilt)
  -> Check what invalidated the elements that rebuilt.
```

Nothing was cached. BuildStream 2.8.2 counts a job that it ended as skipped (`_scheduler/queues/queue.py`, `job.get_terminated()`), and `bga` reads skipped as cached. So the run was called incremental too.

## Decomposition

surfaces: `tools/bst_extract_run.py`, `bga/analyzer.py`
inputs: a stopped build with an empty cache, one with a cached element, a finished build with cached ones
track: judgement

## Required Fix

The extraction takes the elements in `cut_elements` off the build queue's `skipped` and counts them under a key of their own, `cut`; the scheduled count holds them once.

## Out of Scope

A run extracted before: its counts stay as BuildStream wrote them. `bga extract` on its log writes them anew.

## Acceptance Test

A log whose summary says `skipped 2` with one element cut short gives 1 cached, and a finished one gives 2. Mutation: the count as BuildStream wrote it.

## Outcome (round 383, 2027-01-01)

**Premise:** held. The log of the same build, extracted again:

```text
before   {'processed': 4, 'skipped': 2, 'failed': 0}   4 built, 2 already cached
after    {'processed': 4, 'skipped': 0, 'failed': 0, 'cut': 2}   4 built
```

The cache finding is gone with it. A run without the key still has them in `skipped`, and its 6 scheduled elements stay 6; the outside review of the release found them counted twice, as 8. The log of the failed build (6 built, 1 failed) and of a finished one (3 built, 4 cached) give the counts that they gave.

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| M1 | the count as BuildStream wrote it | two cut elements with one cached, and one with none |
| M2 | no floor at 0 | a log whose summary counts no skipped: -1 |
| M3 | the cut elements are not among the scheduled | `test_the_cut_are_scheduled_once[now]`: 5 for 6 |
| M4 | they are added to a run without the key too | `test_the_cut_are_scheduled_once[before]`: 7 for 6 |

### Deviation from the Required Fix

None.
