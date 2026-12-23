# UX-2731: the seeded walk never asks whether a dead holder's token came home

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 254's breaker, pass 2 | **Serves:** a session changing the broker | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_dead_holders_token_comes_home_at_quiet.py`

## Motivation

The walk's invariants bound the pool from above: it reds when a token is paid twice. A token lost until the stop breaks none
of them. In round 254 the head `65091202f` left dead holders' tokens unpaid while the build ran, the walk was green over it,
and only the breaker's own fuzzer (`/mnt/project-files/laneJ-round-254/breaker-4/fuzz4.py`), which checks at quiet, saw it.

## Decomposition

surfaces: `tests/jobserver_harness.py`
inputs: a dead holder whose row was read; one with no row; a decisions file that started over; a proxy never quiet
gap: no check at quiescence
track: judgement

## Required Fix

After some ticks with nothing failing and nobody moving, free plus held plus the documented residuals is the pool.

## Out of Scope

The residuals themselves: a rowless token beside a released living process (`UX-2083`).

## Acceptance Test

Seeds 0 to 2000 are green. Mutation: `_pay_dead` returns False (red on a named seed).

## Decision

`Harness.quiet_check`, called by `walk(..., quiet=True)` before the build's end: the torn write completes, zombies are reaped,
every worker ticks fifteen times with the clock 1.5 s on each time, and no fault lands. Then each unit's unpaid tokens must
fit what a documented reason lets wait. The default stays off, so no pinned seed or digest moves.

| why a token may wait for the stop | row |
|---|---|
| the ledger started over: the books are unknown | UX-1642 |
| the decisions file started over, or the element still runs, and no row names the holder | UX-1656, UX-2083 |
| the dead holder's pid, or its sandbox's, is another process's now | UX-1451 |
| the audit closed its untagged row unpaid, its element having exited once: the next exit, or the stop, pays | UX-1832 |

An element none of whose sandboxes is left owes every token, row or no row: its proxy's drain names what is missing.

## Outcome

```text
$ python3 -m tests.jobserver_harness 0 2001 --quiet        (four shards; 69 s of wall on four cores)
0 red of 2001; of 7,705 tokens dead holders held, 4,530 had no reason to wait and came home
```

About forty in a hundred seeds hold an unpaid token at quiet, and each one has a reason above: no new defect was found. The
first draft let a unit off whole for one reason and `_pay_dead` returning False stayed green over 1,000 seeds; the allowance
counts tokens now.

| mutation, over 40 to 250 seeds | reddened |
|---|---|
| `Broker._pay_dead` returns False (the row's) | 7 of 250; the named one is in the guard |
| `Broker._expire` pays nothing | 15 of 40 |
| `Broker._stale` never looks again | 8 of 250 |
| `PoolController.audit_leaks` pays nobody (no broker) | 5 of 60 |
| one excused token lets its unit off whole | the `_pay_dead` cell: 10 of the 16 seeds that red in 0-499 stay red, 102 does not |

**Correction** (lane P, 2026-12-23): the reading above does not hold at the commit that carries it, 7854199ae, where seeds 478,
636 and 1286 red. No token is lost in them: each was waiting by UX-1832's rule, which the list did not name. With it, 1 of 2,001
is red at 23abf5194: 1961, `UX-2613`'s double payment, which reds without `--quiet` too. The three seeds are cells now.

| the clause removed | 3 of 11 |
|---|---|

The suite walks 80 seeds; the 2,001 are a command. **Not covered:** a proxy that is never quiet; a
loss as small as what an excused holder of the same unit had already had back; and the units whose ledger started over, which
are excused whole.
