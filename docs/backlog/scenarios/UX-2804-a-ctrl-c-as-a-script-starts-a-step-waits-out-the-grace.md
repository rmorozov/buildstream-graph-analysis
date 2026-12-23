# UX-2804: a Ctrl-C as a script starts a long step waits out the grace

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** main's Python 3.14 job on `f09e5fe24`, 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none yet - `tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py` is where it goes

## Motivation

dash runs a command by vfork and drops a SIGINT that comes until its exec: the step never hears it, and the script stops only once the step
ends. With dash 0.5.12, `: > step; sleep 5` and a SIGINT to the group within 0.8 ms of `step`, no bga involved: 118 of 547 were lost. A
loop of short commands lost 0 of 751, since each ends by itself.

Under a capture the same script holds the stop for the whole grace, 300 s, though no `bst` runs. It says so, and a second Ctrl-C ends it
with nothing left (exit 130 after 2.3 s, a step made to lose its first SIGINT). A terminal's own Ctrl-C loses it the same way.

## Decomposition

surfaces: `_Stop.signal` and `_Stop.tell` in `tools/bst_run_wrapped.py`
inputs: a step that lost the signal, a cleanup that the script's own `trap` started, a `bst` in the group
gap: the group is signalled once, and nothing looks for a member that did not hear it

## Required Fix

A step that lost the first SIGINT is told again, and a cleanup command that a `trap` started just after it is not: at the grain of a start
time, 10 ms, the two look alike, and both have SIGINT at its default.

## Out of Scope

A script or a step that ignores SIGINT.

## Acceptance Test

A step made to lose its first SIGINT ends within seconds of one Ctrl-C, and a trap's cleanup of 3 s runs to its end; a mutation that tells
every member again reddens the second (container).
