# UX-3662: a width a Makefile sets below a `-j1` make runs beside the pool

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 313's breaker, 2026-12-25, pre-existing (`358db8101`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_make_finds_its_pool_by_name_when_its_flags_hide_it.py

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

The table's cells, gated: 4. 4.2.1 reads no width in a Makefile and runs one job, as plain make. Mutation: `BGA_POOL` unread by the gate (red).

## Outcome (round 330, 2026-12-26)

Built by [`UX-1844`](UX-1844-an-emptied-makeflags-override-hides-the-pools-auth-from-sub-makes.md): the gate finds the pool by `BGA_POOL`, which no `-j1` hides. `make -j1` over a sub-make whose Makefile holds `MAKEFLAGS += -j8`, a pool of 4, gated:

```text
        4.2.1   4.3   4.4.1
main    1       8     8
now     1       4     4
```

Mutation: `injected()` never asked, and this cell runs one job (red).

**Deviation:** the name is the shim's, not the wrapper's `BGA_PIN_AUTH`, so it holds by path too. With no gate it runs 8 still, as in Out of Scope.
