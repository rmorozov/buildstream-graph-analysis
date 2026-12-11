# UX-2180: a ledger tick carries the capacity it was read against

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Codex on #415 (UX-1936's per-interval capacity, round 215, 2026-12-11) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Since UX-1936 the controller reads capacity per interval (affinity, or the binding quota), but a ledger row does not
record it. `report_block()` calls `ledger_reductions()` with one capacity recomputed at report time and applies it to
every tick, so a capture narrowed from 4 CPUs to 1 and back publishes its narrowed `in_band` ticks as idle-token ticks
(busy compared against `4 - 1`), and `compute_jobserver_block()`'s idle and starved shares are wrong.

## Decomposition

surfaces: `tools/jobserver/controller.py` (the tick row), `tools/bst_native_build_tracer.py` (`ledger_reductions`,
`report_block`)
guards: a scripted ledger whose capacity moves 4 -> 1 -> 4; an old ledger with no capacity column
gap: the reducer applies the report-time capacity to every tick

## Required Fix

Each tick row records the capacity it was judged against; `ledger_reductions()` uses the row's own capacity and falls
back to the report-time one for a ledger that predates the column.

## Out of Scope

Changing how capacity is read (UX-1936); the controller's decisions themselves.

## Acceptance Test

A ledger narrowed 4 -> 1 -> 4 reduces its narrowed ticks as `in_band`, not idle; an old ledger reduces as today.
Mutation: reduce with the report-time capacity (the narrowed case reds).

## Outcome
