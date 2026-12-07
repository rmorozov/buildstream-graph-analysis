# UX-1537: an interrupt escaping the tracer's pool stop skips the copy-out and the pool status, so the books close in a deleted file

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1526` | **Found by:** the UX-1526 verifier, 2026-12-02 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_an_interrupted_pool_stop_still_copies_the_books_out.py`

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

**Round 186, 2026-12-04.** The tracer's `finally` holds an interrupt from `pool.stop()` until the pool status
files and `copy_out` ran, then re-raises it; `Pool.stop` snapshots `PoolStopped` in a `finally` (new
`Pool.stopped`), so an interrupted stop still has a status to write.

### The gap, measured

```text
$ pytest -q tests/unit/test_an_interrupted_pool_stop_still_copies_the_books_out.py    # on 096c0fd03
FAILED ...[_interrupted_at_exit]    FileNotFoundError: .../ledger.jsonl
FAILED ...[_interrupted_in_broker]  FileNotFoundError: .../ledger.jsonl
2 failed
```

### After

```text
$ pytest -q tests/unit/test_an_interrupted_pool_stop_still_copies_the_books_out.py
2 passed
```

### Mutations verified red and reverted

| # | mutation | reddened |
|---|---|---|
| A1 | the tracer's teardown restored to `096c0fd03` (status, then `copy_out`, no `try`) | 2 of 2 |
| A2 | `Pool.stop`'s snapshot taken after the stop, not in a `finally` | `[_interrupted_in_broker]` |
| A3 | the tracer's `raise halted` dropped | `[_interrupted_in_broker]`; `[_interrupted_at_exit]` stays green because `Pool.__exit__` calls the patched stop again |

### Deviation from the Required Fix

`Pool.stop` and `Pool.stopped` in `tools/jobserver/lifecycle.py` too: without them an interrupted stop has no
`PoolStopped` to write. The interrupt still leaves as the raw `KeyboardInterrupt` it was before.

