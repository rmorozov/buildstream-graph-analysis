# UX-1526: an interrupt during pool teardown leaves the controller and broker running

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1511` | **Found by:** the round-182 UX-1511 opus verifier and breaker | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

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

None yet; the architect shapes the row when it is picked.
