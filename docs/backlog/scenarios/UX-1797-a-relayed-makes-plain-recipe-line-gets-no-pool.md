# UX-1797: a relayed make's plain recipe line gets no pool, whatever the auth

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-1862 | **Found by:** round 206 (`UX-1862`'s track, 2026-12-06) | **Serves:** R5, R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

A make with its own `-jN` runs under the `UX-1543` relay, which hands make a pipe of its own. make 4.4 then gives a
recipe line without `+` `--jobserver-auth=-2,-2`, even where the pool bga injected is a fifo (`UX-1862`'s route
does not reach it). Measured: make 4.4.1 `-j4` under a fifo pool of 4, a wrapped `ld.lld` on a plain line runs at
width 1 ("running on the implicit token").

## Decomposition

surfaces: `relay_main` in `tools/jobserver/client/token.c` (the auth it hands its child)
guards: make 4.4.1 and 4.2.1 under the relay, plain and `+` lines, fifo and fd injected pools
gap: the relay's child pool is always an fd pair
track: judgement — the relay offers its sub-pool as a fifo to a make >= 4.4, or its wrapped children reach it another way inside its ceiling

## Required Fix

A wrapped link on a plain recipe line of a relayed make >= 4.4 gets the relay's sub-pool, inside its ceiling.

## Out of Scope

make 4.2/4.3 (no fifo); a make that mints its own pool (`UX-1854`).

## Acceptance Test

make 4.4.1 `-j4` under a fifo pool of 4, a wrapped link on a plain line: width > 1 and peak <= the relay's width.
Mutation: the relay hands an fd pair (red).
