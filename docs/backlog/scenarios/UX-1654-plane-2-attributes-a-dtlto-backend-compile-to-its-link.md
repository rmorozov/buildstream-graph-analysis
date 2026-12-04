# UX-1654: Plane 2 attributes a DTLTO backend compile to the link that spawned it

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Ruslan's DTLTO thread, 2026-12-04 (prototype and readings: /mnt/project-files/dtlto-2026-12-04/) | **Serves:** R1, R2 | **Topic:** capture | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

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
