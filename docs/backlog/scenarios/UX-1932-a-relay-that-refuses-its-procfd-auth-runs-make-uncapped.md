# UX-1932: a relay that refuses a `/proc/self/fd/N` auth still runs make on that pool, with no ceiling

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 209's breaker code pass on 12cced0a7 (`/tmp/brk208-code1/s4.py`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-1844; the guard is that row's

## Motivation

fd 700 a pipe holding 3 bytes, `MAKEFLAGS=--jobserver-auth=fifo:/proc/self/fd/700`, `BGA_TOKEN_RELAY` naming another
pipe's dev:ino, a wrapped `make -j2` running 8 links: `bga-token check` says `unrelated pipe pair` (rc 1), the relay
prints "-j2 not applied, joining the pool uncapped", peak 4 (base: trusted, relayed, peak 2). `bga_trusted` runs only
`[ -p ]`, `bga_make_refs` drops `-j2`, then `token_check`'s dev:ino compare refuses and `relay_uncapped` execs make on
the refused pipe. The verdict's label says "pair" for a single fifo auth.

## Decomposition

surfaces: `bga_trusted`/`bga_make_refs` in `_common.sh`, `relay_uncapped` and `token_check` in `token.c`
guards: the s4.py input; a matching procfd auth stays relayed
gap: the shell's trust check and the C relay's disagree on a procfd auth
track: judgement — refuse before dropping `-jN`, or keep `-jN` when the relay refuses

## Required Fix

A make whose relay refuses its auth keeps its own `-jN`; the refusal names a fifo auth as a fifo.

## Out of Scope

A stranger's pipe at fd N that matches the dev:ino (UX-1797's residual).

## Acceptance Test

s4.py: peak <= 2, rc 0. Mutation: `relay_uncapped` on the refused pipe (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-1844`](UX-1844-an-emptied-makeflags-override-hides-the-pools-auth-from-sub-makes.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): wrapped make 4.4.1 -j2, SUBPOOL=ceiling, fd 700 a FIFO of 3 tokens, BGA_TOKEN_RELAY naming another inode, 10 jobs; control names the right inode.

```text
other: "-j2 not applied, joining the pool uncapped" peak 4, rc 0
match: peak 2
```
