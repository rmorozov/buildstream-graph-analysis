# UX-3960: a line a wrapper or the gate says holds the build while stderr has no room

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-3668 | **Found by:** round 335's breaker, 2026-12-26, pre-existing (`13addcc87`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`UX-3668` bounded every line of `bga-token`. The shell wrappers' `bga_say` is still a plain `printf >&2`, and `jsgate.c`'s `say` a plain `write`. With a
stderr pipe that is full and that nobody reads, killed at 5 s, 4 of 4:

```text
make, no token helper                          held
ld.lld, no token helper                        held
make, BST_TRACE_JOBSERVER_SUBPOOL=nonsense     held
make -j1000000                                 held
```

## Decomposition

surfaces: `bga_say` (`_common.sh`), `say` (`jsgate.c`, no libc name outside musl 1.1)
inputs: a helper there and none; a full pipe, socket and terminal
gap: a diagnostic decides whether the build runs on
track: judgement — a shell has no write that does not wait, so the line needs the helper or a child with a deadline

## Required Fix

No line of a wrapper or of the gate holds a build for longer than the bound of `UX-3668`.

## Out of Scope

What the tool itself writes to stderr.

## Acceptance Test

The four cells and one of the gate with a full stderr: each ends within the bound. Mutation: the plain write (red).
