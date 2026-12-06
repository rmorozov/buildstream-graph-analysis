# UX-1590: a second interrupt in the tracer's status write or copy-out loses the books

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1537` | **Found by:** the round-186 breaker (`tracer2.py`, /mnt/project-files/round-186-breaker/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** test_an_interrupted_pool_stop_still_copies_the_books_out.py

## Motivation

`UX-1537` holds an interrupt from `pool.stop()` until `_write_pool_status` and `copy_out` ran. A second SIGINT
0-4 ms after the first lands inside those two, which nothing defers: `tracer2.py 1000 0.004 2` left the status files
missing in 87 of 1000 runs, no ledger copy in 7, and a copy with no final row in 13. With only the first signal it
is 0 of 500.

## Decomposition

surfaces: `run_traced_build`'s teardown in `tools/bst_native_build_tracer.py`; `publish_raw_log`'s `PublishInterrupted`
guards: a real second SIGINT at each of the status write and the ledger copy leaves both in the output
gap: `copy_out` is interruptible by design (`UX-157`), and a raw log can take minutes to copy
track: judgement — how long a second Ctrl-C may wait is a product call

## Decision

The architect's, round 202, 2026-12-05, on main 973fd4d6.

```text
Route:     the teardown `finally` of `run_traced_build` runs under one `teardown_signals()` guard (shutdown's, exported),
           opened before `pool.stop()`; the pool's guard nests in it. `copy_out` publishes the raw log first, inside
           `interrupts.step()` - the one span a second Ctrl-C may cut (UX-157), reported by PublishInterrupted's
           reason. Then `_write_pool_status` and the small copies (ledger, decisions, invocations, argv, diagnostics)
           run held; a held signal is re-sent once at the guard's close, and `halted` raised after.
           Product call, settled by the row: a second Ctrl-C waits for the status files and small copies, never the
           raw log; the track measures that wait on the largest fixture ledger.
Rejected:  `_io._signals_held` (no `step()`; a nested pool guard would save its recorder); small copies before the raw
           log; argv/diagnostics as cuttable steps; `Pool.stop(then=...)` (UX-1511's rejection); a third interrupt.
Files:     tools/bst_native_build_tracer.py (the teardown `finally` and nested `copy_out`, one import);
           tools/jobserver/__init__.py; tests/unit/test_an_interrupted_pool_stop_still_copies_the_books_out.py
Guard:     a seeded walk: a first real SIGINT in the broker's stop, a second at the k-th line event from the `finally`
           through `move_out`, 20 seeds: three status files, a ledger copy ending in a broker final row, decisions and
           invocations whole, the raw log whole or its reason naming a kept file; plus one paced raw copy a second
           SIGINT cuts inside its step.
Mutation:  drop the guard; raw-log publish outside `step()`; `_write_pool_status` before the guard; no re-send. Each red.
Class:     product (R4)
Invariant: one or two interrupts cut at most the raw log, whose kept location stderr names. Acceptance also:
           tracer2.py 1000 0.004 2 - 0 missing status files, 0 ledger copies without a final row.
```

## Required Fix

Defer signals over the status write and the small copies (ledger, decisions, invocations); keep the raw log's copy
interruptible as `UX-157` made it, and say on stderr what a second interrupt cut.

## Out of Scope

A third interrupt; SIGKILL.

## Acceptance Test

`tracer2.py` at 1000 runs: 0 missing status files and 0 ledger copies without a final row. Mutation: drop the
deferral (red).

## Outcome (round 202, 2026-12-05) — 🟢 Done

**Premise:** held — a second SIGINT 0-4 ms after the first, in the broker's stop, lost the status files or the ledger
copy; the teardown now runs under one `teardown_signals()` guard and only the raw log's copy is cuttable.

### The gap, measured

```text
$ python3 -I tracer2.py 1000 0.004 2      # round-186 breaker repro, sys.path -> main 973fd4d6
{'caught=KeyboardInterrupt': 1000, 'status_missing': 72, 'copy_without_final': 4, 'no_ledger_copy': 6}
```

72/4/6 of 1000 on this host against the row's 87/7/13: the second interrupt lands in `_write_pool_status` or
`copy_out`, which nothing deferred.

### After

```text
$ python3 -I tracer2.py 1000 0.004 2      # sys.path -> this branch
{'caught=KeyboardInterrupt': 977, 'caught=CaptureInterrupted': 23}
$ python3 -I held_wait.py <tree> 50000 200000     # the wait a held Ctrl-C sees: status write + ledger copy
rows=52000 bytes=4751789 status_s=0.108 copy_s=0.003 held_s=0.111 (min of 5)
rows=202000 bytes=18401789 status_s=0.350 copy_s=0.008 held_s=0.358 (min of 5)
# the verifier, busy host: 0.966 s at 202,000 rows / 18.6 MB; 9.3 s at 2,020,000 rows / 184 MB - linear
```

0 status missing, 0 ledger copies missing or without a final row. The 23 `CaptureInterrupted` are a second SIGINT
inside the raw log's step: reported, never lost. A first run left 1 ledger copy missing - a bare
`KeyboardInterrupt` raised in the step outside `publish_raw_log`'s own handler; `copy_out` now catches it and
publishes the raw log held unless it already was. The deferred wait is 0.36 s on the largest guard ledger
(`_write_ledger`, 202,000 rows, 18.4 MB), linear in its size; the seeded walk's 20 seeds landed in decisions 7, status 5,
`PoolShutdown` stop/close 5, ledger copy 1, raw publish 1, `Pool` exit 1.

### Mutations verified red and reverted (7)

| # | mutation | reddened |
|---|---|---|
| A1 | the guard dropped (`nullcontext` with a no-op `step`) | walk, edge, lone: 3 failed, 4 passed |
| A2 | the raw publish outside `interrupts.step()` | paced raw copy, edge: 2 failed, 5 passed |
| A3 | `_write_pool_status` after the guard's close | walk, edge, lone: 3 failed, 4 passed |
| A4 | no re-send (`_given_back`'s `raise_signal` skipped) | lone: 1 failed, 6 passed |
| A5 | the step-edge `except KeyboardInterrupt` never matches | edge: 1 failed, 6 passed |
| A6 | the status write before `copy_out`, still under the guard | order: 1 failed, 6 passed |
| A8 | every small copy before the raw log's step | order: 1 failed, 6 passed |

Reverted from the scratch copy's saved file: 7 passed. The walk alone cannot see A4 - the first interrupt's
`halted` raises whether or not the held one is re-sent - so the lone-interrupt case holds it; nor A6/A8,
whose books still land - the order clause reads the call order and holds those (the verifier's find).

### Deviation from the Required Fix

`copy_out` also catches a bare `KeyboardInterrupt` at the raw step's edge (the 1-of-1000 lost copy above), and
publishes the raw log held; otherwise none.

```text
make lint: All checks passed! · 1267 files already formatted · dev_baseline --check clean (exit 0)
touching selection, 208 files, -n 2, scratch copy: 5544 passed, 110 failed, 2 errors - 22 files that need a
  repository; those 22, the guard, the import boundary and the bind-path guard in the worktree: 613 passed
```

### Review: a log signalled ready is never published again

The steward's breaker (brk397 #2): a second Ctrl-C inside `raw_log_ready` escaped `publish_raw_log` after the log
was moved and its gzip started; the edge branch saw `published` False and moved it again, truncating what the gzip
read - `republish_cells.sh TREE OUT 64 kill 20`: head 20/20 short `.gz`. `progress.raw_log_signals()` counts
`raw_log_ready` before its callback; the edge branch re-publishes only if the count did not move. A cut between
`move_out` returning and `raw_log_ready` still re-publishes - harmless, no reader yet - and `publish_raw_log`'s own
handler covers only `move_out`, never a signalled target. Fixed: kill 64MB 0/20 short, published twice 0/20; none
64MB 0/20. Mutations, `-k reader_starts`: R1 the count check dropped - `assert 2 == 1`, 1 failed (and 5/5 short in
the kill cell); R2 the count after the callback - `assert 2 == 1`, 1 failed. Restored from the scratch copy: 1 passed.
