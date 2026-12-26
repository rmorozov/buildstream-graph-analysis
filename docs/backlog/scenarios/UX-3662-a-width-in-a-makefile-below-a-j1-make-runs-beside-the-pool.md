# UX-3662: a width a Makefile sets below a `-j1` make runs beside the pool

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 313's breaker, 2026-12-25, pre-existing (`358db8101`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A `-j1` make hands its sub-makes no auth, as make itself does. A sub-make whose Makefile holds `MAKEFLAGS += -j8` then mints a pool of its own, and
the gate has no pool to feed it from. `make -j1` over `$(MAKE) jobs`, 12 jobs, a pool of 4, relayed and gated alike:

```text
Makefile             4.2.1   4.3   4.4.1
MAKEFLAGS += -j8     4       8     8
```

With no capture it runs 8 too, so this is one build past the pool, never past what the project asked for. The wrapper cannot read a Makefile. It leaves
the pool's name in `BGA_PIN_AUTH` (`UX-1849`), which the gate could read.

## Decomposition

surfaces: `jsgate.c` (the vault it picks), `token.c` (`relay --attach`)
inputs: `MAKEFLAGS += -j8`, `MAKEFLAGS = -j8`, `override`, on 4.3 and 4.4.1; a pin under a relay; `off`
gap: the gate reads the pool from MAKEFLAGS alone
track: judgement — whether the gate trusts a second name

## Decision

One design with [`UX-1844`](UX-1844-an-emptied-makeflags-override-hides-the-pools-auth-from-sub-makes.md), whose Decision, Proof and Attacks are this row's: part 1 of its Route.

## Required Fix

A pool make mints below a pin is fed from the pin's.

## Out of Scope

A make by path with no gate (`UX-3660`).

## Acceptance Test

The table's cells, gated: 4. Mutation: `BGA_PIN_AUTH` unread by the gate (red).
