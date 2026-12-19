# UX-2287: a raise at the restore loop's back-edge escapes signals held

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 226 implementer, 2026-12-18 (breaker pass 3 fix: adding SIGQUIT to `_HELD` moved the walk onto it) | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`_signals_held`' restore loop (`tools/jobserver/_io.py:286-296`, UX-1700) retries a restore that a raise cut short, but a raise landing at the loop's back-edge, between one try's `break` check and the next, leaves the `try` and escapes with a handler not restored. `test_an_interrupt_at_any_check_point_leaves_the_teardowns_mask_and_handlers.py` fails seeds 141, 151 and 263 of 300 at round 226's head with `_io.py` unchanged from main; CI's fixed seeds miss them. Raising `_RESTORE_TRIES` does not help. Because of this SIGQUIT stays out of `_HELD`, so under the scenario lab's model a QUIT during a token write outside the teardown is not held.

## Decomposition

surfaces: tools/jobserver/_io.py, the check-point walk test
guards: the walk at the three seeds
gap: the restore is not atomic against a check point
track: systems code; designed before built (UX-1904)

## Required Fix

Make the restore atomic against Python check points, for example by doing it under a blocked mask with C-level calls only, then add SIGQUIT to `_HELD`.

## Out of Scope

Signals other than INT, TERM, HUP and QUIT.

## Acceptance Test

The walk passes seeds 141, 151 and 263 with SIGQUIT in `_HELD`, and goes red at those seeds under the old loop.
