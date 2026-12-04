# UX-1635: the ninja auth append can pass ARG_MAX on the whole environment

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1551` | **Found by:** the round-185 `UX-1551` verifier, 2026-12-04 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`UX-1551` bounds the ninja wrapper's appended auth by execve's per-string limit (MAX_ARG_STRLEN), not by ARG_MAX,
the bound on argv and environment together. The verifier padded the environment with other variables beside a short
MAKEFLAGS (`argmax2.py`, round-185 scratchpad): a window of 197 bytes exists where bare ninja 1.13 runs and wrapped
ninja exits 126 (`Argument list too long`). Pre-existing: `UX-1513`'s append had the same window.

## Decomposition

surfaces: `bga_ninja_auth` in `tools/jobserver/client/wrappers/_common.sh`
guards: a wrapped ninja at the largest environment bare ninja runs with exits 0
gap: the append is bounded per string, not on the total
track: judgement

## Required Fix

When the appended auth would take argv plus environment past ARG_MAX, ninja runs on MAKEFLAGS as given and it is said,
as `UX-1551` does past the per-string limit.

## Out of Scope

The per-string bound (`UX-1551`); other wrappers' argv growth.

## Acceptance Test

`argmax2.py`'s largest padding at which bare ninja exits 0: wrapped exits 0 there, read off the run's exit status.
Mutation: the total-size check removed (red).
