# UX-4006: a capture in progress is listed as a build that produced nothing

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 337, reading the store at the owner's daily load ([`UX-3743`](UX-3743-the-store-is-not-read-at-hundreds-of-builds-a-day.md)) | **Serves:** R4, R5 | **Topic:** store | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `capture` · message

**Guard:** `tests/unit/test_a_capture_in_progress_is_listed_as_one.py`

## Motivation

While a build runs, `bga snapshot --list` says of it `(no run directory - the build produced no elements)`. Read from a second terminal during a real capture
([`race.sh`](../../audits/data/round-337/race.sh)). At several hundred builds a day some capture is always in progress.

In the same part: `new_snapshot_dir` asks whether a name is free and then makes it, so two captures that start in the same instant can end one of them with
`FileExistsError` before its build. 139 of 200 pairs of threads released together; no two commands were seen to meet it.

## Decomposition

surfaces: `tools/bga_snapshot.py` (`_list`, `store_listing`), `bga/run_store.py` (`new_snapshot_dir`)
inputs: a live capture, a dead one, one that never started; two starts at once
track: judgement

## Required Fix

The listing says that the capture is in progress. The directory is made without asking first.

## Out of Scope

What `prune` spares (`UX-4003`).

## Acceptance Test

The listing during a held capture; two hundred pairs with no error. Mutation: the old order.

## Outcome (round 340, 2026-12-27)

**Premise:** held. The listing during a held real capture (`UX-4003`'s script), and two hundred pairs of starts
([`age_and_pairs.py`](../../audits/data/round-340/age_and_pairs.py)):

```text
main at 0d14e8ad7   20261227T184328Z   30.1K  build 1.5s + bga 0.5s  (no run directory - the build produced no elements)
this tree           20261227T184328Z   30.1K  build 1.6s + bga 0.4s  (this capture is still in progress)
main at 0d14e8ad7   200 pairs: 97 ended with FileExistsError, 303 directories
this tree           200 pairs: 0 ended with FileExistsError, 400 directories
```

`--format json` has `in_progress: true` on such a row and nothing new on any other (`store/v1`, an addition).

**Mutations** (8 tests): the row not marked 6 red; the reason for an unfinished build printed beside it 3; ask, then make 1.
