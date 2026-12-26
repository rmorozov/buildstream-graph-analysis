# UX-3921: a make that lost its pool and ran one job is named a pool escape

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 330's breaker on 71186d455 (`UX-1844`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

A gated make whose pool is gone fails closed: its seed is swallowed, it runs one job, and says so. The report still names it, `own pool`, width 8, 8 job slots, though it ran one:

```text
$BGA_TOKEN relay 3 -- sh -c 'unshare -r env -u MAKEFLAGS make -j8'    4.3, 4.4.1   peak 1   named, 8 slots
BGA_POOL=1:1:/nope env -u MAKEFLAGS make -j8                          4.3, 4.4.1   peak 1   named, 8 slots
ulimit -n 12; make -j3                                                4.3, 4.4.1   peak 1   named, before UX-1844 too
```

The advisor of round 330 called this the change's largest risk: a rare make that runs slow, and a report that says the opposite. Raised to High for it.

No `attached` row binds that make, as no relay fed it, so its argv width names it.

## Decomposition

surfaces: `swallow`/`ungated` in `jsgate.c`; `pool_escapes.py`
inputs: the three above; a make that really mints and runs 8
gap: nothing in the ledger says a make failed closed
track: judgement - a row from the gate, or the jobs seen at once

## Required Fix

A make that failed closed is not named as one that ran past the pool.

## Out of Scope

Feeding such a make.

## Acceptance Test

The three inputs name nothing; `make -j8` with no gate is still named. Mutation: the fix undone (red).
