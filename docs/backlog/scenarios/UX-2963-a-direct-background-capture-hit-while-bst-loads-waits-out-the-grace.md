# UX-2963: a direct background capture hit while `bst` loads waits out the grace

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 269's breaker, 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Medium:** `tools/bst_run_wrapped.py` · signal

**Guard:** none — open; `tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py` is where it goes

## Motivation

`bga capture run ... -- bst build x &` in a script ignores SIGINT, and `bst` starts with it ignored until it sets its own handler. A stop
0.1 s after `bst` appears sends a SIGINT nobody hears: 12.1 s of a 12 s grace, then SIGTERM; from 0.4 s on it takes 0.3 s with the summary
(real BuildStream 2.8.2, SIGTERM to the capture; main the same, 2 of 2). The default grace is 300 s.
A script's `/path/bst build &` hit in the same moment holds for 12.1 to 12.4 s, on main too, and so does a step that is no `bst`. Inside another
capture the outer one waits as long (12.3 s, 3 of 3); before `UX-2801` it cut that in 2.2 s and left `buildbox-run` at 2 of 3 delays.

## Decomposition

surfaces: `_Stop.tell` or `start_build` in `tools/bst_run_wrapped.py`
inputs: the stop before and after `bst` sets its handler, SIGINT ignored and not
gap: `_Stop.tell` waits for a recorded `bst`'s handler; the direct one has only the group's signal

## Required Fix

A `bst` that ignored the stop's SIGINT, direct or by its path in a script, is told once it hears it, as a recorded one is.

## Out of Scope

A script's own steps (`UX-2801`).

## Acceptance Test

A capture started with SIGINT ignored, its `bst` loading for 1 s, a stop in that second: exit within 5 s and one SIGINT to `bst`. A mutation
that drops the second telling reddens it (container).
