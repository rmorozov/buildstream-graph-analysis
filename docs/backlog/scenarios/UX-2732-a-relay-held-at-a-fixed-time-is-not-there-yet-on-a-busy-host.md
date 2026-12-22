# UX-2732: a relay held at a fixed time is not there yet on a busy host

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 254's push gate at `b1f739c4a` | **Serves:** a session reading a red run | **Topic:** guards | **Area:** tests | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_minted_pools_books_hold_under_every_fault.py`

## Motivation

`[4.2.1-nested, 0,1 closed, the sub relay held across the top's stop-SIGSTOP]` redded once in a push gate of 4,569 tests:
`the fault never landed`. The cell stops the process matching `1:relay --attach` at 0.4 s whether or not it has started. Not
reproduced: 3 of 3 pass quiet, 6 of 6 beside ten busy loops on four CPUs, and 6 of 6 the same on main.

## Decomposition

surfaces: `_timed` and the driver in `tests/unit/test_a_minted_pools_books_hold_under_every_fault.py`
inputs: the timed SIGSTOP and SIGKILL cells; a host too busy to start the sub-make in 0.4 s
gap: the time stands for "the relay holds the pool", which it does not read
track: mechanical

## Required Fix

A timed fault waits until its process exists, then counts its delay.

## Out of Scope

The stop handshake's bound (`UX-2697`).

## Acceptance Test

The cell passes with the sub-make's start delayed past 0.4 s. Mutation: the fixed time again (red on that delay).
