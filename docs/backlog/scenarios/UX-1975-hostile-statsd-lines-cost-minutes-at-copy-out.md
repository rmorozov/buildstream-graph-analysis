# UX-1975: a hostile recc statsd file in the bind costs half a minute of copy-out per file

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the breaker's code pass 2 on round 208 (recc lane), 2026-12-06; scratch b2* under the lane session's scratchpad | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

One 16 MiB bind file of 4095-character lines repeating `recc.action_cache_hit,:1` took `write_sidecar` 36.98 s against 1.85 s for a valid 16 MiB file. Files are capped in size but not in number.

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py` (and its tracer glue). Input classes: the reproduction above; the
UX-1808 fixtures, which must not move.

## Required Fix

Bound the per-line work (stop scanning a line past its first unparsable fragment) and the number of statsd files read per sandbox.

## Out of Scope

Anything outside the recc fold and its sidecar.

## Acceptance Test

The 16 MiB hostile file reads within 2x a valid one; a mutation removing the bound reddens a timing-free work counter.
