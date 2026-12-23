# UX-2963: a `bst` by its path, hit while it loads, waits out the grace

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 269's breaker, 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Medium:** `tools/bst_run_wrapped.py` · signal

**Guard:** none — open; `tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py` is where it goes

## Motivation

`bga capture run ... -- a.sh &`, where `a.sh` runs `/path/bst build`: no shim records that `bst`, and it starts with SIGINT ignored until
it sets its own handler. A stop in its first 0.3 s sends a SIGINT nobody hears, and nothing tells it again: 12.3 s of a 12 s grace (real
BuildStream 2.8.2, `&` in the script, 0 to 0.2 s after `bst` appears; main the same). The default grace is 300 s; a second Ctrl-C ends it.
Inside another capture the outer one waits as long (3 of 3 delays); before `UX-2801` it cut that in 2.2 s and left `buildbox-run` at 2 of 3.

A direct `bst` under its keeper (`--jobserver`) is not told again either: 23.2 to 23.6 s of an 8 s grace, in front and behind, main the
same (fake `bst`, real keeper): behind, the keeper ignores SIGINT for good; in front it passes the one it got on at once.

## Decomposition

surfaces: `_Stop.told_late`, `_Stop.tell` in `tools/bst_run_wrapped.py`
inputs: the stop before and after `bst` sets its handler; by its path in front and behind; one `bst` and two
gap: `tell` looks after recorded builds and a direct one; which process of a script is a `bst` is not known

## Required Fix

A `bst` by its path in a script that ignored the stop's SIGINT, or one under a keeper, is told once it hears it, as a recorded one is.

## Out of Scope

A script's steps that are no `bst` (`UX-2801`); a direct `bst` (told since `UX-2801`).

## Acceptance Test

A background capture of a script, its `bst` by path loading for 1 s, a stop in that second: exit within 5 s and one SIGINT to `bst`. A
mutation that drops the second telling reddens it (container).
