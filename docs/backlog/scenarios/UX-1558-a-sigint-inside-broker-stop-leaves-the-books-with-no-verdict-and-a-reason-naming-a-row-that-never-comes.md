# UX-1558: a SIGINT inside Broker.stop leaves the books with no verdict and a reason naming a row that never comes

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1519` | **Found by:** the round-184 `UX-1519` breaker (reproduced on the split and on the tree before it) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the repro below is the reproduction, written as a test when the fix lands

## Motivation

`brk1519/sigbroker.py` (round-184 scratchpad) pauses 0.2 s at the start of `Broker.stop` and sends a real SIGINT
0.1 s in. The ledger ends with the controller's final row only:

```text
balanced=None  unknown="a broker owns the audit: its final row carries the verdict"   (no broker final, no error row)
```

Unforced: 1 of 180 runs before the split, 0 of 180 after. `PoolShutdown._step` (`tools/jobserver/shutdown.py:46-57`)
catches `Exception` only, so a `KeyboardInterrupt` writes no error row, and nothing writes the `unknown` it records.
A SIGINT inside the admission or controller `stop` already reads "stop() raised". Suspect, unreproduced: one run
with element and proxy mismatched read `balanced=False` with debt, lent and outstanding all 0 (seed 9, ledger lost).

## Decomposition

surfaces: `PoolShutdown` in `tools/jobserver/shutdown.py`; `summarize_jobserver_books` in `tools/jobserver/ledger.py`
guards: a SIGINT at each actor's `stop` leaves a final row whose reason names a row that exists
gap: `BaseException` in the shutdown order
track: judgement, systems

## Required Fix

Catch `BaseException` in `_step`, write the error row, finish the order, and re-raise after the last final row.

## Out of Scope

The tracer's TERM and HUP handlers around `Pool`.

## Acceptance Test

`sigbroker.py` at each actor: every `balanced=None` names a row present in the ledger. Mutation: `except Exception`
(red).

## Outcome
