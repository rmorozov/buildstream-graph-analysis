# UX-1531: a half-written last decision row is counted as read, so that element never runs

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1510` | **Found by:** the round-182 UX-1510 review-fix harness | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the harness pin lands with the UX-1510 merge

## Motivation

`_scan_decisions` counts a half-written last decision row as read, so that element never runs. `_scan_requests` has
the same shape by reading. Repro: `repro_torn_decision.py` in the round-182 review scratchpad (not committed).

## Decomposition

surfaces: `_scan_decisions` and `_scan_requests` in the jobserver package
guards: a row without its terminating newline is not read until it completes
gap: no test writes a torn last row
track: judgement; the architect names the invariant

## Required Fix

Stop a scan at the first line without a newline and leave the remainder for the next poll.

## Out of Scope

The row format itself.

## Acceptance Test

A torn last row is not read; the element runs once the row completes. Mutation: count the partial row (red).

## Decision

None yet; the architect shapes the row when it is picked.
