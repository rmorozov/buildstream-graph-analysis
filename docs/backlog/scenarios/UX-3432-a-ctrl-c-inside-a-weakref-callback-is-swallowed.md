# UX-3432: a Ctrl-C that lands inside a weakref callback is swallowed until the next check point

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `test_a_storm_of_signals_leaves_nothing_behind` in CI on PR 527, seed 11, Python 3.12.16, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`Owner._on` raises `KeyboardInterrupt` in an OPEN span. Where the signal lands inside a weakref callback or a finalizer, Python prints that exception
and drops it. Measured on `d145bb32a`, a SIGINT raised in a weakref callback inside `_run(OPEN, body)`, whose body then sleeps 1 s:

```text
Exception ignored in: <function body.<locals>.<lambda> at 0x7f372427e160>
Traceback (most recent call last): ... raise KeyboardInterrupt
ran on for 1.0 s, presses 1 delivered 1
```

The span runs to its end, however long, and the press counts as delivered, so `held` does not raise it either. The CI cell ended with 130 and failed on
the traceback alone.

## Decomposition

surfaces: `Owner._on`, `_run` and `held` in `tools/capture_owner.py`; `sys.unraisablehook` while an owner is live
inputs: a weakref callback, a `__del__`, a generator's close; OPEN and CUTTABLE; a second press before the first is raised again
journey: press Ctrl-C while a capture reports, and wait
gap: the handler takes a raise for a delivery
track: judgement

## Required Fix

A press whose raise Python dropped is raised again at once in the span it came in, and prints no traceback. Its first signal and exit status stay as they are.

## Out of Scope

A signal before `entry`, which the cells' `SWALLOWED` names.

## Acceptance Test

The span above ends within 0.1 s of the signal with `KeyboardInterrupt` and an empty stderr. Counting the dropped raise as delivered reddens it.
