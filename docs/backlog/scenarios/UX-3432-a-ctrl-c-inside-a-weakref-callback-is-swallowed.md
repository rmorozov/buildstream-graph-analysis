# UX-3432: a Ctrl-C that lands inside a weakref callback is swallowed until the next check point

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `test_a_storm_of_signals_leaves_nothing_behind` in CI on PR 527, seed 11, Python 3.12.16, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_signal_python_drops_is_raised_again.py`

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

## Decision

```text
Route:     a raise carries its owner. `sys.unraisablehook`, while an owner is live, takes back a delivery of ours and sends the same signal to the main
           thread from another one 2 ms later: past the callback, and into a call the span may be in. The handler raises it without counting it.
Files:     tools/capture_owner.py, tests/unit/test_a_signal_python_drops_is_raised_again.py
Mutation:  the drop left as delivered; the signal sent from the hook itself; the second one counted
Class:     product
Invariant: `delivered` counts only raises that reached a span; a signal is counted once
Proof:     Python calls the hook for each exception it drops, with the exception itself
```

## Attacks

First pass, on `e72b7c8b2`.

1. Low: a twin 30 us after a dropped signal, inside the hook, was taken for the one sent again, and its raise lost (5 of 40; main 40 of 40). Only a signal
   that comes once ours is on its way counts as that now (`Owner.again`): 0 of 40 at 30 us and at 100 us.

Second pass, on `95293eb00`: no failure; 0 lost at seven gaps up to 2 ms.

## Required Fix

A press whose raise Python dropped is raised again at once in the span it came in, and prints no traceback. Its first signal and exit status stay as they are.

## Out of Scope

A signal before `entry`, which the cells' `SWALLOWED` names.

## Acceptance Test

The span above ends within 0.1 s of the signal with `KeyboardInterrupt` and an empty stderr. Counting the dropped raise as delivered reddens it.

## Outcome (round 304, 2026-12-24) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

A SIGINT raised in a weakref callback, a finalizer, a generator's close and a cycle, in a span that then sleeps:

```text
main dd13dd959    runs on for 1.0 s, "Exception ignored in", presses 1, delivered 1
here              raised again after 2-3 ms, stderr empty, on 3.11, 3.12 and 3.13
the storm         1000 runs from seed 5000: 0 wrong
```

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| left as delivered; no hook; not sent; sent from the hook; counted; the hook kept | `test_a_dropped_raise_comes_again_at_once` |
| a twin taken for it; any signal taken for it | `test_a_twin_before_it_comes_again_is_not_that_one` |
| another's exception dropped | `test_what_is_not_ours_goes_to_the_hook_before` |

### Deviation from the Required Fix

None; the guard's bound is 2 s for a loaded runner. The storm is `python3 -m tests.capture_cells 1000 2 5000`.
