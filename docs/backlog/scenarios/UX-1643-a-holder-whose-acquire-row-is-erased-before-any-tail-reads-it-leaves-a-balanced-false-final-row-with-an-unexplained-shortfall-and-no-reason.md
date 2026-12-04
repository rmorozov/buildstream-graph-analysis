# UX-1643: a holder whose acquire row is erased before any tail reads it leaves a balanced:False final row with an unexplained shortfall and no reason

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1640` | **Found by:** the round-191 breaker on bfe589739 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** test_each_breaker_find_replays_under_the_harness.py

## Motivation

A host wrapper takes 2 tokens and acquires; the ledger is truncated or rotated before the audit's tail reads that row;
the wrapper is killed. No tail ever held it, so nothing restarts and nothing is dropped (`UX-1642` is the tail that
read it and started over). The final row reads `balanced: False`, names no holder and gives no reason:

```text
$ python3 -m pytest -q tests/unit/test_each_breaker_find_replays_under_the_harness.py -k 1643
a controller final row names 0 of a 2 shortfall      (truncate and rotate both)
$ python3 -m tests.jobserver_harness A B --release UX-1643    (A-B = 0-250, 250-500, 500-750, 750-1000)
14 red of 1000: 12 a controller, 2 a broker final row names N of an N shortfall
```

The `UX-1640` walk excused it under `UX-1642`'s keep-out (an acquire row in a replaced ledger). With `UX-1642`'s
fix-shaped tail (a restart reads the books unknown) and `UX-1642` released, the walk is 0 red of 1000; releasing
`UX-1643` too reddens seeds 974 (`names 0 of a 4 shortfall`) and 989 (`names 1 of a 6 shortfall`).

## Decomposition

surfaces: `tools/jobserver/audit.py` (the final row's verdict), the controller's and broker's final rows
guards: both `test_1643_*` pins, flipped; the walk with its keep-out released
gap: a shortfall the named debt, lent and outstanding do not cover is read as `False` with no reason
track: judgement

## Required Fix

A final row whose vault shortfall its named holders do not cover withholds `balanced` and names the unexplained
shortfall in `unknown`, rather than reading `False` with nothing named.

## Out of Scope

A tail that read the acquire and started over (`UX-1642`). Recovering the erased row.

## Acceptance Test

Both `test_1643_*` cases flip from pins to guards, and the walk with `UX-1643` released is green over seeds 0-999.
