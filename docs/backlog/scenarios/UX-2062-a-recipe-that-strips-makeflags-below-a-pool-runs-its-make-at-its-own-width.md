# UX-2062: a recipe that strips MAKEFLAGS below a pool runs its make at its own width

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the lane E breaker's design pass 1, round 219 (2026-12-13, P1; breakE/NOTES.txt) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; route open (withdrawn from lane E, round 219)

## Motivation

The test is a recipe below a trusted pool that empties or unsets MAKEFLAGS before its sub-make: brk402b's h.py,
`k=3 plus=+ mk=4.4.1 jobs=8 pool=4`.

```text
npre="MAKEFLAGS= "          main peak 24    fix2 (lane E pass 1) peak 24
npre="env -u MAKEFLAGS "    main rc 2       fix2 peak 24    (UX-1927 turns the set -u crash into a mint)
laneE/fix3 (marker + -j1)  peak 3 in both cells, but a two-job rendezvous make hangs (Attacks)
```

A wrapped make with no auth execs untouched ("No auth: untouched"), so its argv `-j8` mints a pool of its own
below the pool its ancestor joined. Invariant J1.

## Decomposition

surfaces: `bga_run_make` (`tools/jobserver/client/wrappers/_common.sh`)
guards: a strip cell (empty, unset) below a relayed pool and below a gated hand-off; 4.2.1, 4.3, 4.4.1; `+` and plain
gap: no state tells a make that an ancestor named a pool
track: judgement, which state marks "below a pool"

## Required Fix

A make below a pool whose recipe stripped MAKEFLAGS is named by the capture. Any cap must respect the recipe's
explicit opt-out, and it must never stop a build that bst alone completes (J3').

## Decision

Withdrawn from lane E in round 219, after breaker pass 2 (the session's call). The route is open.

```text
Route:     none. A recipe that strips MAKEFLAGS has opted out of the pool. The round 219 design (BGA_POOL_ABOVE on
           every auth, with UX-2011's -j1 path below it) hangs a make that needs two jobs at once (Attacks), and
           breaks J3' to keep J1. A route here must respect the opt-out; report-only is the likely shape (the
           capture names the make).
Residual:  after UX-1927, `env -u MAKEFLAGS make -jN` below a pool runs at its own N, as `MAKEFLAGS= make -jN` does on
           main and as plain make does, where main crashed (rc 2). laneE/fix5: peak 24 in both strip cells; the
           rendezvous gives rc 0.
Question:  none until a report-only route is shaped
```

## Out of Scope

- A recipe that scrubs the environment (`env -i make -j8`): no marker survives; the classifier names the make.
- Ninja, cmake and the other wrapped tools below a stripped MAKEFLAGS (`bga_run_wrapped`).
- Rejoining the pool instead of -j1: declined, a recipe that strips MAKEFLAGS has opted out of the pool and a rejoin overrides it.

## Acceptance Test

Written with the route. The rendezvous cell (breakE/rv/rv.sh) must read rc 0 in every version; the strip cells name
the make.

## Attacks

Breaker design pass 2 (round 219, base 3ed646bee; breakE/NOTES2.txt):

- **High · rendezvous.** A pool of 4 above; a recipe `env -u MAKEFLAGS make -f rv.mk -j2` (or `MAKEFLAGS= make ...`),
  where rv.mk's server target reads a FIFO its client target writes (breakE/rv/rv.sh):

  | Prototype | Result |
  |---|---|
  | plain make | rc 0 |
  | main | rc 0 with `MAKEFLAGS=`; rc 2 with the variable unset (the set -u crash) |
  | fix3 and fix4 (this row's marker plus the -j1 path) | rc 124 on 4.2.1 and 4.4.1 |
  | laneE/fix5 (lane E without this row) | rc 0 |

  A route that pins a make whose recipe opted out of the pool can stop a build that bst alone completes. That is the
  reason the route stays open and must respect an explicit opt-out.

## Outcome
