# UX-2672: a relayed `make -jN` keeps a patched bst's ready builds off the pool

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** UX-2670's breaker pass (round 250), 2026-12-22 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A recipe's own `make -jN` that the gate cannot prove is relayed: a finished job's token returns to the relay's pipe and
the next job takes it there, so it never rests in the vault while the make has work. Beside a plain make, bst's ready
builds win a token in 0.02-0.61 s. Beside a relay of 16 over a full pool of 16 slots, jobs of 0.3 s:

```text
main 64df99f03   16 builds ready, one running: the first starts at 21.0 and 21.9 s
UX-2670          18.88 and 25.84 s; the fourth had not started at 30 s
```

A long wide element with its own `-jN` then holds every other chain at one build until it ends.

## Decomposition

surfaces: `tools/jobserver/client/token.c` (the relay), `tools/jobserver/bst_scheduler.py`,
`docs/design/jobserver-protocol.md`
guards: a relayed make over a full pool beside ready builds, and beside a second make
gap: a relay gives tokens home only when its make has nothing to start
track: one, systems, with a design first

## Required Fix

A relay's borrowed tokens pass through the vault often enough that another waiter can win one, without costing the
relayed make its width when nobody waits.

**Invariant:** the relay's own books (`UX-1910`), unchanged.

## Out of Scope

A make the gate feeds (`UX-1859`).

## Acceptance Test

The case above: each build under `UX-2670`'s floor starts within 2 s; with no build ready the relay's width does not
fall; mutation: the relay keeps its tokens as today and the case reds (container).
