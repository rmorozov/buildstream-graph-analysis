# UX-1647: the harness attributes an erased acquire by holder key, so a reused host pid signs a UX-1643 case as UX-1642

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1640` | **Found by:** the round-191 breaker's second pass on 112f6d72d (`test_q1_key_collision.py`) | **Serves:** R5 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_erased_acquire_is_signed_by_the_row_a_tail_read.py`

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

## Outcome (round 205, 2026-12-05) — 🟢 Done

**Premise:** held on unstamped rows only. Since UX-1534 a stamped key carries the start time, so a reused pid has a
key of its own; odd walk seeds and the pins' `stamped=False` still share one. The Acceptance Test's Violation is gone
with UX-1643 itself (closed in round 196: the `.acquires` count names the erasure), and `kept_out` holds neither row,
so a wrong signature excuses nothing today. It would the day either row is kept out again, so the label is fixed.

### The gap, measured

```text
$ python -m pytest -s scratch_1647.py   # the breaker's schedule rebuilt, at 973fd4d6; reuse, kept_out +1642/1643, stamped
RESULT True True True UX-1643 [] None
RESULT True True False UX-1642 [] None      <- B never read by a tail, signed as A's restart
RESULT True False False UX-1642 [] None
RESULT False False False UX-1643 [] None
```

### After

`Harness._append` records an acquire row's end byte on its client; `_erase` signs `UX-1642` only when a tail on the
same inode, reading this ledger generation, has an offset at or past it.

```text
$ python -m pytest -q -p no:xdist tests/unit/test_an_erased_acquire_is_signed_by_the_row_a_tail_read.py
4 passed
$ python3 -m tests.jobserver_harness 0 1000
0 red of 1000
```

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| 1 | `_erase` signs by `c.key in tail.outstanding` again | `test_a_reused_pids_unread_acquire_is_signed_ux_1643[False]` |
| 2 | drop `tail.inode == inode` | `test_a_tail_still_on_the_rotated_file_has_not_read_the_new_ones_row` |
| 3 | drop the generation check (Codex on #394: a truncate keeps the inode and the stale offset) | `test_a_tail_on_the_truncated_file_has_not_read_the_new_generations_row` |

### Deviation

The Acceptance Test asked for UX-1643's Violation; with UX-1643 closed no schedule raises it, so the guard pins the
signature instead.

