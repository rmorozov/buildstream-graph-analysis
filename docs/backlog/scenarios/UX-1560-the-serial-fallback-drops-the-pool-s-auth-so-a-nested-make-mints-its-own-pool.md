# UX-1560: the serial fallback drops the pool's auth, so a nested make mints its own pool

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1543` | **Found by:** breaker on #365 Codex answers, 2026-12-03 (F5) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

With no token helper the wrapper runs `exec "$real" -j1 "$@"` (`tools/jobserver/client/wrappers/_common.sh:820`),
and the relay's "jobserver unavailable (...): running serial" path (`tools/jobserver/client/token.c:637`) does the
same: `-j1` drops the inherited auth for the whole subtree, so a nested `$(MAKE) -j8` under it mints its own pool.
`bga_trusted`'s `/dev/fd` test (`_common.sh:167-168`) also fails with `/proc` unmounted, leaving `make -j8`
unrelayed. Pre-existing.

```text
brk185c/notoken.py        (BGA_TOKEN unset, FIFO P=4)          peak 8; escape ('make -j8 -f Inner.mk', 8) reported
brk185c/unread_fifo.py    (/proc unmounted, FIFO)              relay unavailable -> serial; peak 8
brk185c/flat_real.py      (/proc unmounted, fd pool)           bga_trusted fails -> make -j8 unrelayed, peak 8
```

## Decomposition

surfaces: the serial fallback in `bga_run_make`; `token.c`'s unavailable path; `bga_trusted`
guards: `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`
gap: a subtree outside the pool after a fallback
track: judgement (serial while keeping the auth, or a pin the nested make cannot lift)

## Required Fix

A fallback that runs serial keeps the subtree inside the pool: a nested `$(MAKE) -jN` under it never runs wider
than the pool; a pool whose fds cannot be checked through `/dev/fd` is decided another way or said.

## Out of Scope

A pool the build never had; the relay's width arithmetic.

## Acceptance Test

`notoken.py`, `unread_fifo.py` and `flat_real.py` shapes: peak ≤ 4 under a pool of 4. Mutation: the fallback's
`-j1` back (red).

## Outcome
