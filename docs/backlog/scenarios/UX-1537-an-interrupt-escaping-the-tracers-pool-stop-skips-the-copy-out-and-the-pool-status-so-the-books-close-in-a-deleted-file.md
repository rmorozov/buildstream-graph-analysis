# UX-1537: an interrupt escaping the tracer's pool stop skips the copy-out and the pool status, so the books close in a deleted file

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1526` | **Found by:** the UX-1526 verifier, 2026-12-02 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** none — open; the interrupt-at-stop test lands with the fix

## Motivation

The tracer's finally calls `pool.stop()`, then `copy_out` and `_write_pool_status`. An interrupt that escapes `pool.stop()` skips both calls. The pool's books are then closed only in a file the tracer deletes, so the capture keeps no record of how the pool ended.

Two defects depend on this one: F2 (final-row order after a mid-teardown interrupt makes summarize read the broker's unknown row) and F4 (a handler-clause mutation `unknown or _STOP_RAISED` -> `unknown` survives the suite). Neither is fixed by this row.

## Decomposition

surfaces: the tracer's finally in `tools/` around `pool.stop()`, `copy_out`, `_write_pool_status`
guards: an interrupt injected at `pool.stop()`'s exit; the output directory holds the copied ledger and the pool status
gap: `copy_out` and `_write_pool_status` sit after `pool.stop()` with no `try`
track: bounded; run both writes in a `finally` of their own and re-raise the interrupt after them

## Required Fix

In `tools/bst_native_build_tracer.py`'s finally, run `copy_out` and `_write_pool_status` even when `pool.stop()` raises an interrupt, then re-raise the interrupt.

## Out of Scope

F2 and F4 (named above). The order of the final rows.

## Acceptance Test

An interrupt injected at `pool.stop()`'s exit leaves the copied ledger and the pool status in the output directory and still raises. Mutation: restore the skipped path (red).

## Outcome
