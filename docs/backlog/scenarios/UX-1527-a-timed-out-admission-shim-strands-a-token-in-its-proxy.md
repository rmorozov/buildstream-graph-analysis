# UX-1527: a timed-out admission shim strands a token in an unread admission proxy

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1510` | **Found by:** the round-182 UX-1510 implementer and its opus verifier | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`_admitted_via_broker` returns False after 5 s and closes its fd, but the request stays in `AdmissionBroker._pending`.
A later tick writes a vault token into that element's admission proxy, which nobody reads until stop. Each timeout
narrows the pool by one: three timeouts reproduced vault 0 with proxies [1,1,1], and the next shim's fallback blocks
on an empty vault (a build hang). Reachable with opt-in admission plus `--plan` and a vault empty for 5 s or more.

## Decomposition

surfaces: `AdmissionBroker._pending` and `_admitted_via_broker` in the jobserver package
guards: after a timeout no later tick writes into that request's proxy; a vault token is never stranded
gap: no test times out an admission request and ticks past the timeout
track: judgement; the architect names the invariant

## Required Fix

A timed-out request is withdrawn from `_pending` before its fd closes, so no later tick writes into its proxy; the
vault count after three timeouts equals the count before them.

## Out of Scope

The shutdown path's interrupts (`UX-1526`).

## Acceptance Test

Three timed-out admission requests leave the vault and the proxies with every token accounted for, and the next
shim's fallback does not block. Mutation: skip the withdrawal (red).

## Decision

None yet; the architect shapes the row when it is picked.
