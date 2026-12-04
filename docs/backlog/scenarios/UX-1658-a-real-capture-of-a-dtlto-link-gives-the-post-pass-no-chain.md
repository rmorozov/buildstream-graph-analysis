# UX-1658: a real capture of a DTLTO link gives the backend post-pass no chain to walk

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1654` | **Found by:** the DTLTO round's breaker pass, 2026-12-04 (`rec2.py`, `t3-dtlto.trc` in the session scratchpad) | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`UX-1654`'s post-pass credits a backend to its link by walking ppids to an `ld.lld` whose span holds the backend's
start. On a real `LD_PRELOAD` capture of a wrapped DTLTO link (lld and clang 22.1.8) it never fires: the
post-pass on and off read the same (`work_process_count` 9, peak 4, `serial_owners` []). Two records are missing:
`bga-token` is built `-static`, so the hook writes nothing for the distributor and the chain stops at its pid;
and lld `_exit`s, so the link's own record never closes (the pin arm's link reads `work_process_count` 0 too,
before this round). With both records added by hand, the pass changes peak 5 -> 4.

## Decomposition

surfaces: the hook's exit path (`tools/native_trace/`), `bga-token`'s own record, the post-pass in
`tools/bst_native_build_tracer.py`
guards: a real hooked capture of a DTLTO link through the wrapper; the pin arm's link closes; a direct `ld.lld`
with no wrapper; a link killed mid-run
track: judgement — whether `bga-token` writes its own exec record or the post-pass reads its pid from the ledger,
and how the hook sees an `_exit`

## Required Fix

Give the post-pass both ends of the chain on a real capture: a record for the distributor (or its pid and parent
from the jobserver ledger) and a closed record for an lld that `_exit`s.

## Out of Scope

The synthetic-record behaviour `UX-1654` guards.

## Acceptance Test

A hooked capture of the 12-module fixture through the wrapper's dtlto arm: the link is the serial owner and the
peak is the backend width, not width + 1. Mutation: drop the distributor's record (the pass does nothing, red).

## Outcome
