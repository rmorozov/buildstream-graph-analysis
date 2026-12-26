# UX-3660: a make by absolute path the gate cannot reach stops, or runs past the pool

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 313, the residual `UX-2045` held for the doctor's `jobserver-abs-make`, 2026-12-25 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3766; the guard is that row's

## Motivation

A make run by absolute path passes no wrapper, so the gate (`jsgate.so`) alone holds it to the pool. It is not there in a static make, in one renamed
(neither `make` nor `gmake`), or under a recipe that resets `LD_PRELOAD`. There a make before 4.4 stops with rc 2 on the pool's `fifo:`, and a later one
with its own `-jN` runs beside the pool (`UX-1856`). The doctor names each such line, and `--jobserver-auth-override fd:<element>` avoids the stop.

## Decomposition

surfaces: `tools/jobserver/client/jsgate.c` (the name it accepts), `tools/jobserver_preflight.py`, `tools/native_trace/bwrap_shim.py`
inputs: a static make; `make43` as a name; `env -u LD_PRELOAD /usr/bin/make`; 4.2.1, 4.3 and 4.4.1 each
gap: nothing but the preload stands in front of a make by path
track: none until a real project shows one

## Required Fix

A renamed make is gated by its image, as the probe reads it. The static and the reset one are named in the capture's own report, not the doctor's alone.

## Out of Scope

A sandbox whose libc the source-mode preloads cannot load in: the hook fails there first, and the prebuilt wheel is the answer (`UX-2018`).

## Acceptance Test

`make43 -j8` by path under a pool of 4: peak 4, rc 0. Mutation: the name test put back (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3766`](UX-3766-a-make-that-passes-alone-fails-or-keeps-our-descriptor-at-the-edges-of-the-gate.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
