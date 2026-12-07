# UX-2002: the minted pool's J4 stop bound is one tick of wall time, and a loaded runner overshoots it

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the 0.7.0 cut reading main's cells (2026-12-07) | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** runner: test

**Flake:** tests/unit/test_a_minted_pools_books_hold_under_every_fault.py

**Guard:** none — open; the Acceptance Test names the guard to write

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
