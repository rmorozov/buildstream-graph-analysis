# UX-2056: `make MAKEFLAGS=-j2` on a 4.2.1's argv makes its sub-make a -j2 master whose plain lines hold 900

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-2054 | **Found by:** round 213 breaker/verifier 2026-12-12 (break-2054 pass 2, P2-3) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3766; the guard is that row's

## Motivation

The gate reads make 4.4.1's getopt table: a `MAKEFLAGS=-j8` word on argv is a variable, not a width, so it rewrites
the auth to `900,900` (the `MAKEFLAGS=-j8` ARGV cell). Under 4.2.1 that assignment reaches the `+$(MAKE)` child as
its own `-j2`. The sub-make becomes its own -j2 master, never parses the pair, and its plain lines hold 900. This is
pre-existing, and it is UX-1856's width escape: 4.2.1 keeps an assignment's -jN (UX-1919 (b) shows the same for J5').

## Decomposition

surfaces: tools/jobserver/client/jsgate.c's width scan (may_set_width) or the constructor's mark
input classes: make 4.2.1 and upstream 4.3; `MAKEFLAGS=-jN`, `MAKEFLAGS+=-jN` on argv; `+$(MAKE)` with and without its own -j
guards: a 4.2.1 sub-make cell under an argv `MAKEFLAGS=-j2`
track: judgement - whether the sub-make's own constructor (it sees the width in MAKEFLAGS) or the parent's scan acts

## Required Fix

No plain line of a sub-make that a 4.2.1 argv assignment made its own master holds a fd the auth names.

## Out of Scope

- 4.4.1: declined, it reads `fifo:` and marks its fds itself (UX-2054's table).
- J5' (the attach width), which is UX-1919's.

## Acceptance Test

`python3 -m pytest tests/unit/test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py -q` is green with a
4.2.1 `make MAKEFLAGS=-j2` cell whose sub-make's plain lines hold no fd at 900 or above, and with rc 0. Dropping the
fix reddens it.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3766`](UX-3766-a-make-that-passes-alone-fails-or-keeps-our-descriptor-at-the-edges-of-the-gate.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): make 4.2.1 MAKEFLAGS=-j2 with a + sub-make; plain line's fds; control without the word.

```text
4.2.1 MAKEFLAGS=-j2: sub plain [(900, './vault')] MF s -j2 --jobserver-auth=3,4
4.2.1 no word:       sub plain []
```
