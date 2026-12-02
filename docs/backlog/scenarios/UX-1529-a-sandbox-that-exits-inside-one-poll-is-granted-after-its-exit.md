# UX-1529: a sandbox that starts and exits inside one broker poll is granted the vault after its exit

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1510` | **Found by:** the round-182 UX-1510 review-fix harness | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the harness pin lands with the UX-1510 merge

## Motivation

A sandbox that starts and exits between `_scan_decisions` and `_scan_done` is granted the vault after its exit. Three
tokens are stranded, then booked as surplus at stop.

## Decomposition

surfaces: the broker poll order (`_scan_decisions`, `_scan_done`) in the jobserver package
guards: a sandbox that exits in the same poll it started is never granted tokens after its exit
gap: no test interleaves a start and an exit inside one poll
track: judgement; the architect names the invariant

## Required Fix

Process a sandbox's done marker before any grant decided in the same poll, or refuse a grant to a sandbox already
marked done.

## Out of Scope

Surplus accounting at stop (only the grant order is in scope).

## Acceptance Test

A start-and-exit inside one poll grants nothing after the exit; no token is booked as surplus. Mutation: reorder the
scans back (red).

## Decision

None yet; the architect shapes the row when it is picked.
