# UX-1442: no document names the Plane 2 report's shards, the raw log's copy-out and gzip thread, or the tail's phases

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** review 41 (2026-11-30) | **Serves:** R5 | **Topic:** docs | **Area:** unassigned | **Shape:** bounded | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`UX-1430`..`UX-1440` changed how `bga snapshot`'s tail spends its time: the
raw log moves out of the capture scratch in the `raw log copy-out` phase
(`publish_raw_log`), `RawLogCompressor` gzips it on a thread from
`raw_log_ready`, and the report parses it in pid or sandbox shards
(`shard_records`, `FoldShards`) whose partials the parent merges, with
`JobserverReads` answering the jobserver's readers from the same pairing.
`git grep -l "FoldShards\|shard_records\|raw log copy-out\|RawLogCompressor\|JobserverReads"
-- docs ':!docs/backlog' ':!docs/audits'` printed no file before this review's
edit to `json-contracts.md`, whose one hit is the `shard_records_max_share`
key. `architecture.md` and `areas/tools-native_trace.md` stop at the hook, the
attribution and the jobserver subtool. The `tail_phase` vocabulary
(`bga/disclosure.py`: 10 names) is in no guide either.

## Required Fix

One short chapter in `docs/design/areas/tools-native_trace.md`: the shard
routes (pid, sandbox), what the parent merges and what stays order-sensitive,
the copy-out and gzip order against `raw_log_ready`, and the tail's phase
names with their stage. `architecture.md`'s `bga capture` row links to it.

## Out of Scope

Re-measuring the figures the round 177 and 178 audits already carry; the
chapter cites `docs/audits/perf-snapshot-tail-2026-11-29.md`.

## Acceptance Test

A guard reads the chapter's phase names against `disclosure.VOCABULARIES["tail_phase"]`
and its part names against `["tail_part"]`; a name added to one and not the
other reddens it.
