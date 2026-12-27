# UX-4006: a capture in progress is listed as a build that produced nothing

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 337, reading the store at the owner's daily load ([`UX-3743`](UX-3743-the-store-is-not-read-at-hundreds-of-builds-a-day.md)) | **Serves:** R4, R5 | **Topic:** store | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `capture` · message

**Guard:** none — open, no guard named yet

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
