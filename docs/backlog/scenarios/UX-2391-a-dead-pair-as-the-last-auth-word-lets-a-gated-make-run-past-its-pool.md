# UX-2391: a dead pair as the last auth word lets a gated make run past its pool

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 233 (lane S), breaker design pass 1, pre-existing on main b1386cade, 2026-12-19 (`laneS-round-233/attacks.md`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The gate reopens MAKEFLAGS' last auth word as the vault; make reads the same last word. When that word is a pair
naming fds make does not hold, make runs on its own width while the live `fifo:` word ahead of it is never the pool.

```text
gated, MAKEFLAGS " --jobserver-auth=fifo:{vault} --jobserver-auth=3,4" (or =2,2), talk cell, -Orecurse:
    4.2.1, 4.3, 4.4.1, every close set (none, 1, 2, 1+2, 0+1+2):   peak 8 (pool 4), vault +++ back
the dead pair first, then the fifo word:                            peak 4
```

J1: the pool is exceeded. Not stdio: the same on every close set.

## Decomposition

surfaces: `jsgate_body`, `reopen` (`tools/jobserver/client/jsgate.c`); `relay_main`'s `last_auth` (`token.c`)
input classes: last word a dead pair, a stdio pair, a live pair; with a live earlier word, without one
guards: a gated cell per version with a dead last pair
track: judgement - which word is the pool when make's own last word names nothing live

## Required Fix

A gated make whose last auth word is a dead pair stays inside the pool: peak at most 4, the vault its seed.

## Out of Scope

- Closed stdio: lane S (UX-2063).

## Acceptance Test

A cell per version: ` --jobserver-auth=fifo:{vault} --jobserver-auth=3,4`, gated, peak at most 4, vault seed back.
