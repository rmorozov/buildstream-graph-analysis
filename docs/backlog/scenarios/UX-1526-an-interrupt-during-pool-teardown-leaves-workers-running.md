# UX-1526: an interrupt during pool teardown leaves the controller and broker running

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1511` | **Found by:** the round-182 UX-1511 opus verifier and breaker | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_pool_owns_its_fds_from_open_to_close.py`

## Motivation

A KeyboardInterrupt inside `PoolShutdown.stop` at the controller step leaves the controller and the broker running,
with 5 fds, for the life of the process (base and head alike). A SIGTERM between `Pool`'s `_stop_ran = True` and
`PoolShutdown.stop()` does the same. An interrupted build plus a failed FIFO unlink raises PermissionError and loses
CaptureInterrupted.

## Decomposition

surfaces: `tools/jobserver/lifecycle.py` (`Pool`, `PoolShutdown`) and the tracer's interrupt path
guards: after an interrupt at each `PoolShutdown` step, no worker thread alive and 0 pool fds open; CaptureInterrupted survives a failed unlink
gap: no test raises at the controller step or between `_stop_ran` and `stop()`
track: bounded

## Required Fix

Run each shutdown step so a raise in one still attempts the rest; set `_stop_ran` only once `stop()` has run; an unlink error
chains to CaptureInterrupted rather than replacing it.

## Out of Scope

The admission shim's timeout (`UX-1527`).

## Acceptance Test

An injected KeyboardInterrupt at the controller step leaves no worker thread and no pool fd. Mutations: drop the
per-step `finally` (red); move `_stop_ran = True` before `stop()`'s first step, so a SIGTERM there skips it (red);
let an unlink error replace CaptureInterrupted (red).

## Decision

Architect, 2026-12-02. Premise correction: `PoolShutdown` is in `pool.py:1539`, not `lifecycle.py`; the interrupt escapes
because `_step` catches `Exception` only (`pool.py:1566`), so the broker step never runs. SIGTERM is already a KeyboardInterrupt (`_sigterm_is_an_interrupt`).

```text
Route:     PoolShutdown keeps one record of the steps it has begun, written in each step's own finally; stop() runs every
           step not yet recorded, each in try/finally so a BaseException in one still runs the rest and sets that worker's
           _stop, then re-raises the first; Pool keeps one PoolShutdown and drops _stop_ran, so _close re-enters stop() and
           only never-begun steps run; the tracer wraps `with Pool`: when interrupted, any teardown error is raised as
           `CaptureInterrupted(...) from` it
Rejected:  set _stop_ran after stop() (a stop that raised mid-step runs again and writes a second final row); catch
           BaseException in _step and swallow it (Ctrl-C lost); suppress the unlink error (hides an EACCES FIFO left behind)
Files:     tools/jobserver/pool.py (PoolShutdown.stop, _step); tools/jobserver/lifecycle.py (Pool.stop, _shutdown, _close);
           tools/bst_native_build_tracer.py (3083-3135); tests/unit/test_the_pool_owns_its_fds_from_open_to_close.py
Guard:     test_the_pool_owns_its_fds_from_open_to_close.py - FAULTS gains stop_interrupt {admission, pool, broker} (a
           KeyboardInterrupt from that worker's stop on its first call), begin_interrupt (from `_step` before its first
           worker.stop) and interrupt_unlink (build interrupt + EACCES unlink): each case ends with no pool thread alive,
           books.open == {}, and interrupt_unlink raises CaptureInterrupted whose __cause__ is the PermissionError
Mutation:  _step back to `except Exception` with no finally chain; record a step before it runs; the tracer lets the
           close error replace CaptureInterrupted - each red
Class:     product (R4)
Invariant: every started worker is told to stop exactly once and every pool fd is closed once, whichever step an interrupt
           lands on; seeded: the UX-1511 walk, 14 -> 19 cases, one fault each
```

Estimate ~35 production + ~50 test lines; implementer on opus; breaker after merge (systems, invariant named).

## Outcome

**Invariant:** every started worker is told to stop exactly once and every pool fd is closed once, whichever
shutdown step an interrupt lands on. Held by the UX-1511 walk, 14 -> 19 cases: `stop_interrupt` {admission,
pool, broker} (a KeyboardInterrupt from that worker's `stop` on its first call), `begin_interrupt` (from
`PoolShutdown._step` before its worker's `stop` is entered), `interrupt_unlink` (build interrupt + EACCES
unlink). Each case now also asserts no pool thread alive and each started worker's `stop` called once.

### The gap, measured

```text
$ python3 -m pytest -n 1 -q -p no:randomly tests/unit/test_the_pool_owns_its_fds_from_open_to_close.py
      # the new guard, with pool.py, lifecycle.py and the tracer at 5564c4290 (git show)
FAILED ...[0]  AssertionError: ('begin_interrupt', None)
FAILED ...[12] PermissionError: [Errno 13] refused: '.../bind/jobserver'          # interrupt_unlink
FAILED ...[15] AssertionError: ('stop_interrupt', 'admission')
FAILED ...[16] AssertionError: ('stop_interrupt', 'broker')
FAILED ...[17] AssertionError: ('stop_interrupt', 'pool')
FAILED ...test_the_tracer_stops_the_pool_once_and_copies_its_ledger_out_after   # TypeError: base `_step` is static
6 failed, 15 passed in 47.97s
```

All five new seeds red at base: an interrupt in a step left the later workers' threads running (each stuck
thread costs the test's 5 s join), and the EACCES unlink replaced CaptureInterrupted. The sixth is the test's
surface: it now counts `_step` calls, which base declares `@staticmethod`.

### The close, measured

```text
$ python3 -m pytest -n 1 -q -p no:randomly tests/unit/test_the_pool_owns_its_fds_from_open_to_close.py
21 passed in 2.13s
$ python3 -m pytest -n 1 -q $(python3 tools/dev_touching.py --base 5564c4290 --list)    # 206 files
4997 passed, 64 skipped, 8 warnings in 412.94s (0:06:52)
```

### Mutations verified red and reverted (6)

| # | mutation | reddened |
|---|---|---|
| M1 | `PoolShutdown.stop` catches `Exception`, not `BaseException` (no chain over an interrupt) | 3 (`stop_interrupt` x3: a thread alive) |
| M2 | `_step` records its step only on return, not in `finally` | 3 (`stop_interrupt` x3: a worker told to stop twice) |
| M3 | `stop()` records a step before `_step` runs it | 1 (`begin_interrupt`: admission never told to stop) |
| M4 | the interrupted worker's `_stop.set()` dropped | 3 (`stop_interrupt` x3: a thread alive) |
| M5 | `Pool._shutdown` builds a fresh `PoolShutdown` per call (the `_stop_ran` mutation's successor) | 15 (14 seeds + the once test) |
| M6 | the tracer's `except` re-raises the teardown error, not `CaptureInterrupted from` it | 1 (`interrupt_unlink`) |

`python3 .../mutate.py` per row: the file restored from a pre-mutation copy, `PYTHONDONTWRITEBYTECODE=1`; 21
passed after the last revert.

**Review fixes** (breaker at 0958dbc6c, `closeint.py`: a real SIGINT at the third `os.close` in
`PoolShutdown.close`): `_close_fds` forgets its fds before `close`, so the interrupt left 7 of 9 FIFO fds open.
`close` now reads each fd's file first and, in a `finally`, closes every fd still naming its own file: 0 of 9
open, none twice. The walk adds `close_interrupt` (before close 1 and 3, after close 2 and 4): 23 cases, 25 passed.

| mutation | reddened | count |
|---|---|---|
| the pre-fix loop, no `finally` | seeds 1-4 (every `close_interrupt`) | 4 failed, 21 passed |
| the `finally` closes every fd again | 18 seeds: closed twice | 18 failed, 7 passed |
| the `finally` closes only fds never identified | seeds 1-4 | 4 failed, 21 passed |
