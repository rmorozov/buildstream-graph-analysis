# UX-2980: a token left for a build is withdrawn while bst is busy

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 270's breaker, second sighting of its file and class (`UX-2414`), 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/jobserver/controller.py` · ordering

**Guard:** none yet - `tests/unit/test_a_waiting_build_gets_the_relays_offers.py` is where it goes

## Motivation

With memory binding and bst's loop busy 100 ms at a time, a token left in the vault for a ready build is withdrawn by the controller before
bst reads it: 0 to 2 times in 45 s. The build waits for the next one. Round 249 read the same file from the other side: one shortage can
take two tokens, the wait's and the ticket's.

## Decomposition

surfaces: the withdraw path in `tools/jobserver/controller.py`
inputs: a loop busy past 50 ms, memory binding, a ready build under the floor
gap: the controller cannot tell a token left for a build from one nobody wants

## Required Fix

A withdraw that finds a build waiting takes no token that build would have had next, or the Decision says why memory comes first.

## Out of Scope

How many tokens a memory shortage takes (`UX-2610`).

## Acceptance Test

A controller short of memory beside a waiting build and a loop 100 ms late: the withdraws of a token left for it are 0 in 45 s, or the Decision's bound (container).
