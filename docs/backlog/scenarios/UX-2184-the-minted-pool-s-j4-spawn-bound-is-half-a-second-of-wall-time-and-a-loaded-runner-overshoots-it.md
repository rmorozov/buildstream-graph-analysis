# UX-2184: the minted pool's J4 spawn bound is half a second of wall time, and a loaded runner overshoots it

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** backlog overview 2026-12-14, main's push cells | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Flake:** tests/unit/test_a_minted_pools_books_hold_under_every_fault.py

**Guard:** `tests/unit/test_a_minted_pools_books_hold_under_every_fault.py::test_a_seeded_fault_leaves_the_minted_pools_books_whole`

## Motivation

`17ddc049` test (3.14): `[4.4.1-EFBIG append 3-fsize]` "J4, make waited 0.6311 s in the spawn, 0.0105 s its own stall,
0.0000 s its tree on a run queue" against `EXEC_S` 0.5. UX-2002 subtracted the tree's run queue from the stop window
only; `_windows` passes a constant 0.0 for the spawn window.

## Required Fix

The spawn window subtracts the driver tree's run-queue seconds as the stop window does. Never skip the cell.

## Out of Scope

The stop window (UX-2002).

## Acceptance Test

Three whole-file runs under six CPU burners on 4 cores: 0 fail, spawn slack less run queue well inside `EXEC_S`; a 2 ms
`EXEC_S` still reddens the spawn window (container).

## Outcome (round 220, 2026-12-14) — 🟢 Done

**Premise:** held — the spawn window carries the scheduler's share too: under load most of its slack is run queue.

### The gap, measured

```text
17ddc049 test (3.14): 4.4.1 EFBIG append 3 fsize (adaptive): J4, make waited 0.6311 s in the spawn, 0.0105 s its own
stall, 0.0000 s its tree on a run queue        # _windows: spawn appended with a literal 0.0
```

### After

```text
$ 3 x pytest -n4 tests/unit/test_a_minted_pools_books_hold_under_every_fault.py, six `while True` burners, 4 cores
194 passed in 84.09s / 84.55s / 84.91s
spawn 372 windows: max waited-held 0.1828 s, max less run queue 0.0592 s, max run queue 0.1354 s
stop  272 windows: max less run queue 0.9990 s (the unanswered cells, ANSWER_S + TICK_S)
```

The spawn window opens with the `socketpair` event's `queued()` reading and closes on the first `send ctl +`'s,
through UX-2002's `_queued`. The runner's 0.63 s was not reproduced here; locally the share is 74% of the worst slack.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | `EXEC_S = 0.002` (the spawn bound still bites past the subtraction) | 66 failed, 63 on "in the spawn" |

### Deviation from the Required Fix

None. If the runner's 0.63 s was not run queue (a disk stall on exec), the cell reds again and this row reopens.
