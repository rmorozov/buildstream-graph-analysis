# UX-1655: a SIGINT storm on the main thread stops the pool with no broker verdict and no reason

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker pass on the integrated round, 2026-12-04 (`poolstorm5.py`, `early.py`, /mnt/project-files/steward-breaker-2026-12-04/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

The tracer calls `pool.stop()` on its main thread (`tools/bst_native_build_tracer.py:3216`, the `finally` after the
build's `KeyboardInterrupt`). A SIGINT while `_teardown_signals` is being built is caught as `early`
(`tools/jobserver/shutdown.py:50-69`) and the block runs unguarded; a later one raises in `Broker.stop`, the next out
of `_step`'s except at the error-row append (`shutdown.py:183`). `_begun['broker']` is set, so `Pool.__exit__` never
retries. `poolstorm5.py`: 5 of 136 real storms ended with no broker final row and no reason. `early.py early` (three
real `os.kill`s) reproduces it every run; mode `none` writes both rows. This is the signature `UX-1648` attributed to
an unreachable thread: the stopper is the main thread and a real signal reaches it.

## Decomposition

surfaces: `_teardown_signals`, `PoolShutdown._step` and `Pool.__exit__` in `tools/jobserver/shutdown.py`
guards: SIGINT as the guard is built, in `Broker.stop`, and at the error-row append, on the main thread
gap: an `early` signal leaves the block unguarded and `_begun` blocks the retry
track: judgement — which step owns the retry after a raise at its own error row

## Required Fix

Stop ends in a verdict or a reason under any SIGINT sequence: an `early` signal keeps the block guarded, and a raise
at the error-row append leaves the step retryable by `__exit__`.

## Out of Scope

The mask leak with a second thread alive (`UX-1649`); the tracer's own death before the copy (`UX-1590`).

## Acceptance Test

`early.py early`: the ledger holds the broker's error row and final row. Mutation: drop the `early` guard (red).

## Outcome
