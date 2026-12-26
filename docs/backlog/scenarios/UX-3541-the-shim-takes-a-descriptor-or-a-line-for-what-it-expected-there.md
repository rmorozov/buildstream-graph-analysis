# UX-3541: the shim takes a descriptor or a line for what it expected there

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the breaker, rounds 295 and 305, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `shim` · over-pool, `shim` · message, `shim` · lost-data

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Two sightings of one class, neither from a real build. With descriptor 2 closed at start under the `fd` style, the pool's FIFO opens as descriptor 2 and
the sandbox's stderr lands in the pool as tokens: `BST_TRACE_JOBSERVER_AUTH=fd shim 2>&-`. And `sandbox_make` on a decision row is the first line
`make --version` prints, so a wrapper that says `note: ...` first is named as the make, though the version beside it is read correctly.

## Joined in round 325

Raised from Low (`UX-3751`): round 305 found four more lines of the same probe.

## Decomposition

surfaces: `tools/native_trace/bwrap_shim.py` `open_jobserver_fd`, `probe_make`
inputs: descriptors 0, 1 and 2 closed; a make that prints a line before its version
gap: what is there is taken for what was expected
track: mechanical

## Required Fix

The pool's descriptor is never 0, 1 or 2, and `sandbox_make` is the line that holds the version.

## Out of Scope

A make that prints no version.

## Acceptance Test

The shim started with `2>&-` hands an auth above 2 and the pool gains no byte; a make that prints a note first is named by its version line.
