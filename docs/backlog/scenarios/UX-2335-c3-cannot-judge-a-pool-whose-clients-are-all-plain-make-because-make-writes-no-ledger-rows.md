# UX-2335: C3 cannot judge a pool whose clients are all plain make, because make writes no ledger rows

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** lane L's real-bst runs, 2026-12-19: C3 `unjudged` (no acquire rows) on every `auto` run of a make-only topology, `pass` on `patched` only through bst's scheduler rows | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

C3 pairs `acquire` rows with releases or refunds. Only bga's wrappers, relays and the patched scheduler write them; a
plain make reads tokens off the pool's pipe without a row. On the generated topologies (make only) every `auto` run's C3
is `unjudged`, so the lab's leak checker never judges the arm it was built to watch.

## Decomposition

surfaces: `tools/vcpu/checks.py` (`c3`), `tools/vcpu/topology.py` (a wrapped tool per element, or a relay)
guards: a make-only auto run either reads C3 from another plane (the vault at close against held tokens) or the topology carries a wrapped client
gap: the leak checker reads one plane that make never writes
track: judgement

## Required Fix

Decide: C3 reads the vault at close against the seed and moves (C1's reckoning) when no client wrote rows, or the
generator gives each element a wrapped link (`ld` under bga's wrapper) so rows exist.

## Out of Scope

The wrappers' own row format.

## Acceptance Test

A make-only `auto` run's C3 reads `pass` or `fail`, never `unjudged`, and a planted lost token reds it.
