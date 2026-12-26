# UX-3295: a red stop bound names make's slow calls and not the relay's

**Priority:** Low | **Status:** 🔴 Not Started | **Found by:** round 291, CI on #517 | **Serves:** a session reading a red run | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_minted_pools_books_hold_under_every_fault.py`

## Motivation

`UX-2697` moved the ledger and stderr to memory and closed. `J4` has redded once since, with nothing in the message to say why:

```text
job 159365281995, 921a8efba, green on 092c65910:
4.4.1 between seed bytes 4 stall (adaptive): J4, make waited 0.1202 s in the stop, 0.0023 s its own stall,
0.0000 s its tree on a run queue; its calls over 15 ms from there: []
```

Make ran under the hook that #517 changes, but had no slow call; the relay is static, so no hook is in it. 25 runs of the three stall
cells on that head and 25 on main, beside four busy processes: 75 stops each, the longest wait 0.23 ms and 0.24 ms, none red.

**Second sighting**, 2026-12-25, main `aa8cbf58f`, bst-tests on 24.04, job 160264585086: the 4.4.1 chain with a sub-make killed, waited 0.144 s, its slow calls `[]`.
Here 40 of 40 passed, there and on `0e8e0747d`.

## Decomposition

surfaces: `_slow` and the `J4` message in the test; the relay's events in `tests/minted_fault.py`
inputs: a relay held in one call inside the stop; a clean stop
track: judgement

## Required Fix

On a red `J4`, name the relay's state across the wait as make's is named: its calls over 15 ms, or that it was runnable or asleep.

## Out of Scope

The bound itself.

## Acceptance Test

A relay held 100 ms in one call inside the stop reds `J4` and the message names that call; a mutation that drops the relay's part reddens it.
