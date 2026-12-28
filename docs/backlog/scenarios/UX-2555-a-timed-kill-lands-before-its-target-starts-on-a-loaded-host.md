# UX-2555: a timed kill lands before its target starts on a loaded host

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1911 | **Found by:** `new-tests` on the round-242 pull request, 2026-12-22 | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_minted_pools_books_hold_under_every_fault.py`

## Motivation

`minted_fault._kill_at` signals a process by a clock from make's start. Beside CI's 6 burners the second relay had not
started 0.4 s in, so the signal went to nobody: `4.4.1 chain-wrap, R2 continued before R1's stop SIGKILL: the fault never
landed`, once in 2 runs of 30.

## Required Fix

The schedule waits for its targets and keeps its spacing. "The fault never landed" stays as strict as it is.

## Out of Scope

The stop bound's own reds under load (`UX-2002`, `UX-2184`).

## Acceptance Test

A target that starts 1 s late is hit by every kill of its schedule. Mutation: the wait removed.

## Outcome (round 242, 2026-12-22)

With cores free every target is up 0.004-0.145 s after make's start (23 timed cells); the first signal is at 0.4 s. The
clock now starts late by whatever the last target took past 0.15 s, and `ended` is read on the same clock. With cores free
nothing moves.

The 51 cells with a timed kill or a relay hand-off, `nice -n 8` beside 8 busy loops on 4 cores, two workers:

```text
before   3 failed, 48 passed   each "the fault never landed" (wrap; chain and chain-wrap with R2 held)
after    51 passed
```

CI's own cell at `nice -n 15` beside 12 loops: red before, green after. The file with cores free: 195 passed.

| mutation | red |
|---|---|
| the wait removed | 1 |
| the wait kept, the schedule not moved | 1 |
| `ended` read from make's start again | 1, green until the cell compared it with the last kill |

**Deviation:** none.
