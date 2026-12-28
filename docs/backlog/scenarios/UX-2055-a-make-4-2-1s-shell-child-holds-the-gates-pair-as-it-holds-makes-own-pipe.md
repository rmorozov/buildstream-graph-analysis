# UX-2055: a make 4.2.1's `$(shell)` child holds the gate's pair, as it holds make's own pipe

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-2054 | **Found by:** round 213 breaker/verifier 2026-12-12 (break-2054 pass 1, finding 4) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3766; the guard is that row's

## Motivation

UX-2054 restated J3 for 4.2.1 as recipe lines only. A 4.2.1 `$(shell)` child holds fd 900, the gate's O_RDWR
description of the pool FIFO (break-2054 `t1`: `head 4.2.1 shellfn: 900=pool`, the same under every route).
Without the gate, 4.2.1 and upstream 4.3 do the same with make's own pipe in a sub-make (`3=pipe 4=pipe`, arch-43
`exp/shsub.mk`); Ubuntu's patched 4.3 does not. A tool run from `$(shell)` can take tokens from the pool. It can
lose one but never mint one.

## Decomposition

surfaces: tools/jobserver/client/jsgate.c (a new exec-time step, not the constructor)
input classes: make 4.2.1 with and without a width; `$(shell)`, plain line, `+` line, re-exec
guards: a `$(shell)` cell on 4.2.1 in the pre-4.4 path file
track: judgement - it needs a mechanism 4.2.1 lacks, an inherit step for recursive children

## Required Fix

No named fd reaches a 4.2.1 `$(shell)` child, and a 4.2.1 `+` child still gets the pair with its width.

## Out of Scope

- 4.3: UX-2054 already marks the fds there, and 4.3's `$(shell)` holds none.
- make's own pipe in a 4.2.1 sub-make's `$(shell)`: that is make's behaviour, not the gate's.

## Acceptance Test

`python3 -m pytest tests/unit/test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py -q` is green with a
`$(shell)` cell on 4.2.1 holding no fd at 900 or above. The existing 4.2.1 `+$(MAKE)` cells keep "jobserver
unavailable" out of stderr. A mutation that drops the new step reddens the `$(shell)` cell.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3766`](UX-3766-a-make-that-passes-alone-fails-or-keeps-our-descriptor-at-the-edges-of-the-gate.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): gated make 4.2.1 and 4.3 on a FIFO pool; fds of a shell-function child and a plain line.

```text
4.2.1 rc 0 $(shell) [(900, './vault')] plain []
4.3   rc 0 $(shell) [] plain []
```
