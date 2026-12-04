# UX-1647: the harness attributes an erased acquire by holder key, so a reused host pid signs a UX-1643 case as UX-1642

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1640` | **Found by:** the round-191 breaker's second pass on 112f6d72d (`test_q1_key_collision.py`) | **Serves:** R5 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the repro below is the reproduction, written as a test when the fix lands

## Motivation

`Harness._erase` signs an erased acquire `UX-1642` when a tail holds that holder key, else `UX-1643`. With UX-1643
released: A is held by the tail, killed and reaped; host pid A comes back as B, which acquires; truncate, kill B.
`b.erased` reads `UX-1642` and `stop()` raises nothing; the same schedule without A reads `UX-1643` and
`names 0 of a 2 shortfall`. Walk seeds 0-999: 0 such erasures (`sweep_attr.py`), so the walk's figures stand.

## Decomposition

surfaces: `tests/jobserver_harness.py` (`_erase`, `_replaced`)
guards: the breaker's schedule as a pin of the attribution
gap: sign by the row a tail read (offset), not the key
track: bounded

## Required Fix

Sign an erasure by whether a tail's offset passed that row's end, per tail.

## Out of Scope

UX-1642 and UX-1643 themselves.

## Acceptance Test

The reused-pid schedule raises UX-1643's Violation with UX-1643 released.
