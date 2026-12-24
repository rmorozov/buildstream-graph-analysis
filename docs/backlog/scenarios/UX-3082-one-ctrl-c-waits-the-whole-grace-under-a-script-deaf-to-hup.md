# UX-3082: one Ctrl-C waits the whole grace under a script that also ignores HUP

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's joint attack on PRs 484 and 485, 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Medium:** `tools/bst_run_wrapped.py` · signal

**Guard:** none — open; `tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py` is where it goes

## Motivation

`bga capture run ... -- ./w.sh`, one SIGINT to the capture, real BuildStream 2.8.2, `w.sh` running `bst ... build all.bst` after its trap:

| trap | grace | ends |
|---|---|---|
| `trap '' INT TERM` | default, 300 s | 18 s, on main `18af04dee`, 484, 485 and the two joined |
| `trap '' INT TERM HUP` | default, 300 s | still about 50 processes at 45 s, when the watch ended: 7 of 7, on the same four |
| `trap '' INT TERM HUP` | 2 s | 32 s, nothing left (joined only) |

So one more ignored signal turns an 18 s stop into one that waits for the grace. `UX-2961` and `UX-2963` show the same wait from
other causes. Not established: which step of the stop relies on HUP.

## Decomposition

surfaces: `_Stop` in `tools/bst_run_wrapped.py`
input classes: each of INT, TERM and HUP ignored or not; a recorded `bst` and one by its path
guards: the seconds from one Ctrl-C to the exit, per class

## Required Fix

A stop reaches a recorded `bst` whatever its script ignores, without waiting for the grace.

## Out of Scope

A `bst` by its path (`UX-2963`); a stopped shim (`UX-2961`).

## Acceptance Test

The second row of the table ends as the first does, and `bst` gets one SIGINT (container).
