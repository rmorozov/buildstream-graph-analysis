# UX-1654: Plane 2 attributes a DTLTO backend compile to the link that spawned it

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Ruslan's DTLTO thread, 2026-12-04 (prototype and readings: /mnt/project-files/dtlto-2026-12-04/) | **Serves:** R1, R2 | **Topic:** capture | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

In-process ThinLTO backends are threads of one `ld.lld` process. Under DTLTO each is a
`clang -c <module>.o -fthinlto-index=… -o <module>.<n>.<pid>.native.o` process under the distributor, so
Plane 2 sees per-module backend cost for the first time. Read as ordinary compiles, they count twice
(once at `-flto=thin -c`, once in the link) and the link's own span reads as nearly idle.

## Decomposition

surfaces: Plane 2's command classing in `bga/` (the exec fold), the correlate element object
guards: a DTLTO link under the jobserver; a DTLTO link with no jobserver; an in-process ThinLTO link (unchanged);
a separate-thin-link build (`--thinlto-index-only` then `clang -fthinlto-index=` steps with no lld ancestor)
track: judgement — the last class has no link ancestor and must stay a compile; the journey is `correlate`

## Required Fix

Class an exec carrying `-fthinlto-index=` as a ThinLTO backend of its nearest `ld.lld` ancestor: fold it into
that link's command, and name the module. A build that already uses DTLTO is read the same way, with no
jobserver.

## Out of Scope

Requiring DTLTO to see backends: bga never requires an intervention to answer a question.

## Acceptance Test

A captured DTLTO link of the 12-module fixture reports one link with 12 backends named, and no 12 extra compiles.
Mutation: drop the class (24 compiles, red).

## Outcome
