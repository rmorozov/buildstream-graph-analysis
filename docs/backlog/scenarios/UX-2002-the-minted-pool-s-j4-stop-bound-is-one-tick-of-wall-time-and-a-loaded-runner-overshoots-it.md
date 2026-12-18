# UX-2002: the minted pool's J4 stop bound is one tick of wall time, and a loaded runner overshoots it

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the 0.7.0 cut reading main's cells (2026-12-07) | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** runner: test

**Flake:** tests/unit/test_a_minted_pools_books_hold_under_every_fault.py

**Guard:** `tests/unit/test_a_minted_pools_books_hold_under_every_fault.py::test_a_seeded_fault_leaves_the_minted_pools_books_whole`

## Motivation

`test_a_seeded_fault_leaves_the_minted_pools_books_whole` asserts each stop handshake ends within `TICK_S` (10 ms) of wall
time past make's own stall. Main's matrix overshot it twice in a day, by a few milliseconds, on different seeds:

- `5219b728` test (3.14): `[4.4.1-mid-refill-midrefill]` "make waited 0.0128 s in the stop, 0.0002 s its own stall"
- `0943deea` test (3.13): `[4.3-EFBIG append 4-fsize]` "make waited 0.0151 s in the stop, 0.0001 s its own stall"

The tick is token.c's poll interval; the wall window adds the relay's wake-up latency, which the runner's load sets.

## Required Fix

J4 reads the relay's own tick count (or a bound that names the scheduler's share), not a wall window another job can stretch.
Never skip the cell.

## Out of Scope

token.c's tick.

## Acceptance Test

20 whole-file runs under 6 CPU burners on 4 cores: 0 fail; a relay that waits two ticks before answering the stop reddens it.

## Outcome (round 212, 2026-12-11) — 🟢 Done

**Premise:** held — the overshoot is the scheduler's, not the relay's: under six CPU burners on 4 cores the stop
window's slack reached 8.6 ms while a sleeping probe thread beside the cell read 0.3 ms, and the make tracer's own
run queue 0.85 ms.

Restores: J4 bounds `waited - held - queued` by one tick, where `queued` is the run-queue seconds every thread of the
driver's tree spent between `send ctl .` and done's EOF (`minted_fault.queued`, `/proc/<pid>/task/<tid>/schedstat`;
the relay is in the tree, adopted by the subreaper), plus a traced relay's own when its tracer reaps it inside the
window (read before the reap, `relay.json`'s `queued`).

```text
$ 20 x `pytest -n4 tests/unit/test_a_minted_pools_books_hold_under_every_fault.py`, six `while True` burners, 4 cores
tree only:                 runs passed 19 failed 1   (4.4.1 EFBIG append 5: 19.6 ms, 0.4 held, 7.5 queued)
tree + reaped relay:       runs passed 20 failed 0
stop slack less run queue, 5 loaded runs, 120 stops: max 1.35 ms
```

| Mutation | Guard |
|---|---|
| the relay sleeps two ticks before answering a stop (`token.c`, attach loop) | red: 34 of 58 cells, J4 |

### Deviation from the Required Fix

None: the bound names the scheduler's share as measured on the processes the handshake runs through.

