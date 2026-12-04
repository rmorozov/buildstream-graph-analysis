# UX-1654: Plane 2 attributes a DTLTO backend compile to the link that spawned it

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan's DTLTO thread, 2026-12-04 (prototype and readings: /mnt/project-files/dtlto-2026-12-04/) | **Serves:** R1, R2 | **Topic:** capture | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_dtlto_backend_is_credited_to_its_link.py`

## Motivation

In-process ThinLTO backends are threads of one `ld.lld` process. Under DTLTO each is a
`clang -c <module>.o -fthinlto-index=… -o <module>.<n>.<pid>.native.o` process under the distributor, so
Plane 2 sees per-module backend cost for the first time. Read as ordinary compiles, each is its own one-off owner
and the link they belong to is never credited with their time (Decision).

## Decomposition

surfaces: Plane 2's command classing in `bga/` (the exec fold), the correlate element object
guards: a DTLTO link under the jobserver; a DTLTO link with no jobserver; an in-process ThinLTO link (unchanged);
a separate-thin-link build (`--thinlto-index-only` then `clang -fthinlto-index=` steps with no lld ancestor)
track: judgement — the last class has no link ancestor and must stay a compile; the journey is `correlate`

## Decision

The session's, 2026-12-04, from a read of Plane 2's fold (`tools/bst_native_build_tracer.py`).

Plane 2 counts no translation units; what is wrong is
ownership. Each backend is a separate work process with a unique signature (its `-fthinlto-index=` and `-o`
names), so `_serial_owners` splits the link's time over N one-off owners and never credits the link, and its
interval overlaps the `ld.lld` interval that spans it, so `_PerElementParallelism` reads peak N+1.

- A post-pass, like `_BlockedTime`'s parent resolution (`_BlockedTime._parent`): a record carrying
  `-fthinlto-index=` whose nearest `ld.lld`/`lld` ancestor exists is a backend of that link.
- A backend's serial-owner signature is its link's. Its interval stays work; the link's own interval stops
  counting as work while it has a live backend child (it is waiting, as `_BlockedTime` already says), so peak
  reads N, not N+1.
- `bga-token` (the distributor) is classed orchestration.
- A backend with no lld ancestor (the separate thin-link build) is untouched.

## Required Fix

Class an exec carrying `-fthinlto-index=` as a ThinLTO backend of its nearest `ld.lld` ancestor: fold it into
that link's command, and name the module. A build that already uses DTLTO is read the same way, with no
jobserver.

## Out of Scope

Requiring DTLTO to see backends: bga never requires an intervention to answer a question.

## Acceptance Test

A DTLTO link of the 12-module fixture: its serial owner is the link, not 12 backend signatures, and its peak work concurrency is 12, not 13.
Mutation: drop the post-pass (12 owners and peak 13, red).

## Outcome

**The gap measured** (`PYTHONPATH=. python3 measure.py`, the 12-module fixture of the guard, post-pass dropped):

```text
parallel fixture   peak 13  work_process_count 13
sequential, -j1    serial_owners [ld.lld -o app 100.0 s, clang -c ... m0 6.0 s, clang -c ... m1 6.0 s]  (12 backend owners, top 3 shown)
```

**The close measured** (same fixture, post-pass in):

```text
parallel fixture   peak 12  work_process_count 13
sequential, -j1    serial_owners [ld.lld -o app 100.0 s]
python3 -m pytest -q tests/unit/test_a_dtlto_backend_is_credited_to_its_link.py   8 passed
python3 -m pytest -n 2 -q <dev_touching.py --list, 189 files>   5068 passed, 13 failed, 64 skipped
  the 13: tests/ci_reference.json unfetched in the worktree; after `tools/dev_records.py fetch` the 7 files holding them: 144 passed
```

Golden snapshot and report schema: no test in the 189 moved; `per_element_parallelism` keeps its keys.
`tests/quality_reference.json` adopted `tools/bst_native_build_tracer.py` file_lines 11700 -> 11809 (`dev_sizes.py --adopt --force`).

**Mutations** (`tools/bst_native_build_tracer.py` restored from a copy after each; guard file run):

| mutation | red | count |
|---|---|---|
| M1 `resolve` returns before the post-pass | link reads peak 13; serial owner not the link; shard merge peak 13 | 3 failed, 5 passed |
| M2 `bga-token` removed from `ORCHESTRATION_BINARIES` | the distributor is orchestration | 1 failed, 7 passed |
| M3 link work interval kept whole | peak 13 (direct and merged) | 2 failed, 6 passed |
| M4 ancestor test drops the span containment | a backend whose parent pid was an earlier, finished link | 1 failed, 7 passed |
| M5 backend owner entries kept | serial owner is 12 signatures | 1 failed, 7 passed |

M4 survived the first six tests (the guard did not discriminate a recycled parent pid); the eighth test was added for it.

**Deviations from the Decision.** (1) The backend's owner entry is dropped, not relabelled with the link's signature: the link's interval already spans it, so a relabel sums N+1 overlapping intervals under one signature (a `-j1` stretch would credit the link N+1 times its wall). (2) `work_process_count` stays the original process count (13); peak, mean, lifetime and span read the link split into its backend-free stretches. (3) "Name the module" (Required Fix) is not done: the Decision does not carry it and no field exists for it. (4) `ld.lld`/`lld` only; a link with no observed exit, or a backend outside the link's span, stays untouched.
