# UX-1528: a failed ledger read is treated as current, so a holder is refunded twice or not at all

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1510` | **Found by:** the round-182 UX-1510 review-fix harness | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the harness pin lands with the UX-1510 merge

## Motivation

`_HolderTail.refresh` answers EIO with the tail it last read. `_gone_holders`' re-read after the liveness test then
refunds a holder that already released: 3 refunded, 0 lost. `_close_holders_of` leaves holders the exit refund already
paid, so the audit pays them again: 4 refunded, 2 lost.

## Decomposition

surfaces: `_HolderTail.refresh`, `_gone_holders`, `_close_holders_of` in the jobserver package
guards: a read that fails is reported as unknown, never as the last tail; no holder is refunded twice or left unpaid
gap: no test injects EIO into the ledger re-read
track: judgement; the architect names the invariant

## Required Fix

A failed refresh returns unknown and the caller refunds nothing on it; each holder is paid once across the exit refund
and the audit.

## Out of Scope

The tail's torn-row read (`UX-1531`).

## Acceptance Test

Each reproduction (EIO on the re-read, EIO in `_close_holders_of`) pays every holder exactly once. Mutation: restore
the last-tail answer on EIO (red).

## Decision

None yet; the architect shapes the row when it is picked.
