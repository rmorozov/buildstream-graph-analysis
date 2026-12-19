# UX-2235: the make relay's books test reds intermittently in CI

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-1910 | **Found by:** lane P CI on PR #426 (1529e0cc6) and main's bst-tests on 2346e988, round 224, 2026-12-18 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Two cells of `tests/unit/test_a_minted_pools_books_hold_under_every_fault.py` red once each in CI on trees where the
same job is otherwise green. On #426 at 1529e0cc6, `test (3.12)` red
`test_a_daemon_holding_the_lifeline_never_holds_the_outer_recipe[(sleep 20 &), make SIGKILLed]` with `running + free 7,
vault 6` (pool 4), on Python identical to 3867e5bd0, where the job was green. Locally it passed 15 of 15 runs. On main
2346e988, bst-tests red `test_relay_mains_hand_off_never_mints[no kill]` with `vault 4 at most, 4 + -1`. A negative
`opened` or a running + free past the pool is either a books defect in the relay or a sampler that reads mid-move.

## Decomposition

surfaces: the make relay's hand-off (`relay_main`), the cell's sampler `relay_main_cell`
input classes: a reap with a daemon holding L, a clean hand-off, CI load
guards: the two cells under load (stress-ng or a parallel suite) for N runs, the sampler read under one lock

## Required Fix

Decide whether the over-read is in the relay or the sampler. Fix the relay if its books move a token twice. Otherwise
make the sampler read running and free as one snapshot.

## Out of Scope

The bst keeper (UX-2220): neither cell runs it.

## Acceptance Test

Both cells, 200 runs under CPU load in the container: no over-read, and a mutation that releases before `g` reddens
the first (container).
