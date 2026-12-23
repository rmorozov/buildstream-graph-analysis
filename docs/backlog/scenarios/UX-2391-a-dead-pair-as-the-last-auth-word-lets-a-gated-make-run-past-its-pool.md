# UX-2391: a dead pair as the last auth word lets a gated make run past its pool

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 233 (lane S), breaker design pass 1, pre-existing on main b1386cade, 2026-12-19 (`laneS-round-233/attacks.md`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py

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
Route:     for a make with its own -jN past 1 the pool is the last `fifo:` word that names a live one. The make
             wrapper, when it refuses the last word, tries the earlier `fifo:` ones and rewrites MAKEFLAGS to the last it
             trusts (`bga_auth_word`), else `-2,-2` as today; also from any `-2,-2` back. jsgate, for a make reached by path, reopens its vault the same way and leaves MAKEFLAGS
             alone: a make with its own -jN mints a pool and is fed; one without reads its dead word and runs -j1.
Rejected:  - An earlier pair word: its numbers may by now be another pipe's (attack 1).
           - relay_main and jsgate alone: the wrapper has dropped the live word before either runs.
           - Refuse to run the -jN when the last word is dead: UX-2012's plain-make width with no pool at all.
Files:     tools/jobserver/client/wrappers/_common.sh, tools/jobserver/client/jsgate.c
Size:      about 30 added
Guard:     tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py: a dead `3,4` last, wrapped and by
             path, relayed and gated, three versions
Mutation:  only the last word read; `-2,-2` passed over; an earlier pair taken: each in each of the two files; a make
             with no -jN given the live word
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

## Attacks

### Pass 1, on the Decision (breaker design pass, `8751dc170`)

Drivers in `/mnt/project-files/lane-w-round-258/attacks/`; none in the repo.

1. `_common.sh`, jsgate.c · an earlier pair can name fds since reused for a stranger's pipe: its bytes were read as tokens
   (`w1.py`). **Medium.** Answered: only an earlier `fifo:` word, and none past `-2,-2`, a make's own refusal.
2. `_common.sh` · a make with no -jN below a dead last word ran wide where plain make runs `-j1`. **Medium.** Answered:
   the live word is taken only under a -jN past 1.
3. `_common.sh` · an abandoned `GMfifo` that still exists is taken as live: the make runs at peak 1. **Low.** Kept: it
   stays inside its pool.

### Pass 2, on the built code (breaker, `dfcd7ff5a`)

1. `_common.sh` · an earlier `--jobserver-fds=fifo:` was passed over, jsgate took it. **Low.** Both take it now.
2. `_common.sh`, jsgate.c · `-2,-2` followed by a dead pair revived the word ahead of it. **Low.** The search now ends at
   any `-2,-2`.

## Outcome (round 258, 2026-12-23) — 🟢 Done

**Premise:** held; the relayed route ran past the pool the same way, and so did a make reached by path.

### The gap and the close, measured

` --jobserver-auth=fifo:{vault} --jobserver-auth=3,4`, two sub-makes `-j8`, pool of 4 (`zz.sh`):

```text
                              main 443a2e8d1   this commit
4.2.1, 4.3, 4.4.1, relayed    peak 8           4
the same, gated               peak 8           4
the same, gated, by path      peak 8           4
```

### Mutations verified red and reverted (11)

| mutation | reddened |
|---|---|
| only the last word read, in the wrapper and in jsgate | a dead last word leaves the live one the pool |
| `-2,-2` passed over, in each | a pool make refused is not revived |
| an earlier pair taken, in each | the same, `a pair` |
| the older `--jobserver-fds=` spelling unread; a dead FIFO taken, in the wrapper | the older spelling; a pool make refused is not revived |
| an empty word ends jsgate's search; the wrapper takes the first live FIFO | the last live one is the pool |
| a make with no -jN given the live word | it stays serial |

### Deviation

The live word is taken for a make with a `-jN` past 1, from a `fifo:` word alone, and never past `-2,-2`, wherever it stands.
