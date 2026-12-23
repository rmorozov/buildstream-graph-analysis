# UX-2391: a dead pair as the last auth word lets a gated make run past its pool

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 233 (lane S), breaker design pass 1, pre-existing on main b1386cade, 2026-12-19 (`laneS-round-233/attacks.md`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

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

## Decision

```text
Route:     the pool is the last auth word that names a live one. The make wrapper, when it refuses the last word, tries
             the earlier ones from the end and rewrites MAKEFLAGS to the first it trusts (`bga_auth_word`), else
             `-2,-2` as today. jsgate, for a make reached by path, reopens its vault the same way and leaves MAKEFLAGS
             alone: a make with its own -jN mints a pool and is fed; one without reads its dead word and runs -j1.
Rejected:  - relay_main and jsgate alone: the wrapper has dropped the live word before either runs.
           - Refuse to run the -jN when the last word is dead: UX-2012's plain-make width with no pool at all.
Files:     tools/jobserver/client/wrappers/_common.sh, tools/jobserver/client/jsgate.c
Size:      about 30 added
Guard:     tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py: a dead `3,4` last, wrapped and by
             path, relayed and gated, three versions
Mutation:  only the last word read, in each of the two files
Class:     product
Invariant: J1, the summed width of the makes under the pool <= its slots
Proof:     is an earlier word a pool: the trust rule the last word gets, no other. Its tokens are the outer make's or
             bga's; a make that joins it takes and returns them as any client.
Split:     with UX-2393
```

## Out of Scope

- Closed stdio: lane S (UX-2063).

## Acceptance Test

A cell per version: ` --jobserver-auth=fifo:{vault} --jobserver-auth=3,4`, gated, peak at most 4, vault seed back.
