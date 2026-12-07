# UX-1442: no document names the Plane 2 report's shards, the raw log's copy-out and gzip thread, or the tail's phases

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** review 41 (2026-11-30) | **Serves:** R5 | **Topic:** docs | **Area:** unassigned | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_the_tail_chapter_names_every_phase.py`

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

## Outcome (round 200, 2026-12-05) — 🟢 Done

**Premise:** held.

### The gap, measured

```text
$ git grep -l "FoldShards\|shard_records\|raw log copy-out\|RawLogCompressor\|JobserverReads" -- docs ':!docs/backlog' ':!docs/audits'   # main 3ca511e7
docs/design/json-contracts.md          # the shard_records_max_share key only
```

### After

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_the_tail_chapter_names_every_phase.py
4 passed in 0.29s
```

`tools-native_trace.md` gains "After the build": the copy-out before `raw_log_ready` and the gzip thread after
it, the sandbox shards (64 MB floor, 8 workers, the two-thirds sample), the two phases, what the parent merges
and the one order-sensitive answer (`JobserverReads`' ranked pid-to-element), and the phase, stage and part
names. `architecture.md`'s `bga capture` row links it.

### Mutations verified red and reverted (5)

| # | mutation | reddened |
|---|---|---|
| M1 | a `tail_phase` added to `bga/disclosure.py` | 1 of 4 |
| M2 | a `tail_part` added | 1 of 4 |
| M3 | `timeline` dropped from the chapter | 1 of 4 |
| M4 | `analyze` timed `before_build=True` in `bga_snapshot.py` | 1 of 4 |
| M5 | `jobserver readers` dropped from the chapter | 1 of 4 |

### Deviation from the Required Fix

The guard also reads the stages and which phase `progress.timed(..., before_build=True)` marks `before`. Routing
is by sandbox only (`UX-1439`); the "pid" route the Motivation names is gone from `_route`.
