# UX-1843: make 4.3 re-applies its inherited width past a kept MAKEFLAGS append, outside the relay

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 203's fourth breaker pass (`pk2/inner6.sh`, scratch) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-1848; the guard is that row's

## Motivation

GNU make 4.3 (Ubuntu 24.04's `/usr/bin/make`) re-applies the `-jN` it inherited in MAKEFLAGS whenever a
command-line `MAKEFLAGS+=` word is present ("-jN forced in makefile: resetting jobserver mode") and builds a private
pool. An outer 4.3 `-j3` running three wrapped makes with `MAKEFLAGS+=-k -j2` (rewritten `MAKEFLAGS+=-k`) peaks at
9, on base and head, with no `BGA_TOKEN` or under `widen`; `adaptive` and `ceiling` peak 3 because the relay strips
`-j` from the environment. Make 4.2.1 and 4.4.1 peak 3 in every mode. The user's argv run without the wrapper also
gives 9, so this is make's own escape the wrapper does not close. The wrapper keeps an emptied append as `MAKEFLAGS+=-`
on purpose (round 203: dropping it segfaulted 4.4.1 on 174 of 3615 argvs and let `-t` reach sub-makes), so
`MAKEFLAGS+=-j2` alone also peaks 9 here; the fix belongs in the environment, not the argv.

## Decomposition

surfaces: `bga_run_make`'s no-token and `widen` paths in `_common.sh`
guards: make 4.3 × modes none/widen × a kept `+=`, by the relay's rows, not the width peak alone
gap: no guard runs make 4.3; the wrapper reads the width but leaves the inherited -j to make
track: judgement — strip the inherited `-j` from MAKEFLAGS in those modes, or refuse the shape

## Required Fix

Under make 4.3, a kept command-line `MAKEFLAGS+=` word inside a pool never yields a make wider than the pool.

## Out of Scope

Make 4.2.1 and 4.4.1 (measured clean).

## Acceptance Test

The peak harness with make 4.3, outer `-j3`, three wrapped makes with `MAKEFLAGS+=-k -j2`: peak ≤ 3 in each mode.
Mutation: the fix undone (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-1848`](UX-1848-a-makeflags-value-make-expands-to-a-width-escapes-the-pool.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): Three wrapped 4.3 makes with MAKEFLAGS+='-k -j2' under inherited -j4, mode widen: 12 without gate, 4 with. ceiling and 4.4.1: 4.

```text
1843-j4inherit-widen 4.3 gate=1 peak=4 ran=36
1843-j4inherit-widen 4.3 gate=0 peak=12 ran=36 '-j4 forced in makefile'
1843-j4inherit-widen 4.4.1 gate=1/0 peak=4
1843-j4inherit-ceiling 4.3 gate=1/0 peak=4
```
