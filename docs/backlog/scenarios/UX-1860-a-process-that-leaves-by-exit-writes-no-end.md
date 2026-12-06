# UX-1860: a process that leaves by `_exit` writes no END, so a link outside a bga wrapper never closes

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1740` | **Found by:** round 204 (`UX-1658`), 2026-12-05 (`tests/fixtures/dtlto_link/direct.trace`) | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

The hook's END is a destructor. lld leaves by `_exit` (`lld::exitLld`), so a link with no `bga-token` above it
(no wrapper, a jobserver off, a build that already runs DTLTO) has a START and no END: on
`tests/fixtures/dtlto_link/direct.trace` the link reads open, `work_process_count` 12 of 13 and serial owners all
backends. `UX-1658` closes it only where `bga-token` reaps it; `UX-1740` writes the opens window at `_exit` and
names this END out of its scope.

## Decomposition

surfaces: `tools/native_trace/hook.c` (an `_exit`/`_Exit` interposer, beside `UX-1740`'s)
guards: a direct `ld.lld` link; a vfork child that `_exit`s (its END is its own, not its parent's); a process whose
own END and a `bga-token` reap END both arrive
track: judgement — one interposer with `UX-1740`; after `PR 380`, which rewrites the hook's exit path

## Required Fix

A process that leaves by `_exit` or `_Exit` writes its END first, with its rusage, as the destructor does.

## Out of Scope

A process killed by a signal: only its reaper can see that (`UX-1658`).

## Acceptance Test

`direct.trace` re-recorded by `tests/fixtures/dtlto_link/capture.py`: the link is closed by its own END, the serial
owner, and peak 4. Mutation: the interposer's END removed (the link open, red).
