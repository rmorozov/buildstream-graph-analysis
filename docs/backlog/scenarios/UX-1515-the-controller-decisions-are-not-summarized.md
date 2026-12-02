# UX-1515: the controller's decisions are not summarized, so an oscillating pool reads as a working one

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** analysis | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

Row 18 of the jobserver scenario doc (2026-12-01), taken by no round. The controller logs each
add and withdraw with its reason, but nothing counts decisions by reason or flags a pool that
grows and shrinks on alternate ticks.

## Decomposition

surfaces: `tools/jobserver/ledger.py`'s decision reader; the report's `jobserver` block
guards: a scripted controller run that oscillates
gap: the oscillation rule - direction changes per minute, or a reversal within N ticks
track: bounded

## Required Fix

Publish decisions by reason and an oscillation count; name the rule in the report.

## Out of Scope

Changing the controller's policy.

## Acceptance Test

A scripted run alternating add and withdraw reports its reversals; a steady run reports 0.
Mutation: count same-direction steps (red).

## Decision

Architect, 2026-12-02.

```text
Route:     the controller row gains `cause` from a closed tuple CONTROLLER_CAUSES (each handler returns action,
           cause, reason; MemoryGate.withhold returns its cause); ledger.py counts rows by (action, cause) and
           reversals = consecutive add/withdraw moves flipping direction within REVERSAL_TICKS = 4 (1 s), the rule's
           text published beside the count in jobserver_pool.decisions
Rejected:  prefix-classifying the free-text reason (it embeds numbers); flips per minute; counting withdraw_held
Files:     tools/jobserver/pool.py (PoolController.tick, _handle_overload, _handle_underload); tools/jobserver/memory.py;
           tools/jobserver/ledger.py; tests/unit/test_the_controller_decisions_are_summarized.py (new)
Guard:     tests/unit/test_the_controller_decisions_are_summarized.py - alternating busy_cores reports reversals > 0,
           a steady climb 0; every row's cause in the tuple
Mutation:  count same-direction steps; count withdraw_held; a cause outside the tuple
Class:     product (R4)
Invariant: none - no token path changes
```

Estimate ~60 production + 80 test lines, sonnet. After UX-1510 (edits PoolController.tick), with UX-1514.

## Outcome
