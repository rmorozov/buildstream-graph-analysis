# UX-2057: on 4.2 and 4.3 the relay's `fifo:/proc/self/fd/700` source reaches plain lines unnamed after the rewrite

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-2054, UX-1942 | **Found by:** round 213 breaker/verifier 2026-12-12 (break-2054 pass 2, P2-4) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3766; the guard is that row's

## Motivation

When a relay offers its pool as `fifo:/proc/self/fd/700` (UX-1942, token.c:987), fd 700 is the source the path
names. jsgate rewrites the auth of a 4.2/4.3 to `900,900`. After that the auth no longer names 700, UX-2054's mark
never sees it, and fd 700 reaches every plain line (break-2054 `run700.sh`). Lose-not-mint holds: 700 is a
description of the same pool. J3 does not.

## Decomposition

surfaces: tools/jobserver/client/jsgate.c's to_pair, or token.c's offer to descendants
input classes: make 4.2.1 and upstream 4.3 below `relay N --style fifo --`; plain line, `+` line, sub-make
guards: a relay-700 cell on both versions
track: judgement - whether the gate marks a `/proc/self/fd/N` source after its rewrite, or the relay's contract for
descendants (UX-1942) changes

## Required Fix

After the rewrite, no plain line holds the fd a `fifo:/proc/self/fd/N` auth named. A `+` child that reads the
original `fifo:` (4.4.1 below the 4.3) still finds its pool.

## Out of Scope

- 4.4.1: declined, it is never rewritten (UX-1856).
- The relay's lifeline L (UX-1910), the gate's one inheritable fd.

## Acceptance Test

`python3 -m pytest tests/unit/test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py -q` is green with a cell
that runs 4.2.1 and 4.3 under a `fifo:/proc/self/fd/700` auth: fd 700 is absent from every plain line, and rc is 0.
Dropping the fix reddens it.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3766`](UX-3766-a-make-that-passes-alone-fails-or-keeps-our-descriptor-at-the-edges-of-the-gate.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): gated 4.2.1 and 4.3 under fifo:/proc/self/fd/700 (fd 700 opened by hand, not by a relay).

```text
2057 4.2.1 gate rc 0 plain [(700, './vault')]
2057 4.3   gate rc 0 plain [(700, './vault')]
```
