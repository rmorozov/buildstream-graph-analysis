# UX-1533: a host pid reused while the audit refunds it loses the new holder's tokens

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1532` | **Found by:** the round-182 opus verifier of UX-1532 (probe P5) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py`

## Motivation

The audit judges a dead host holder gone and is paused at its refund write; the host hands its pid to the next
wrapper, which acquires 1 and dies. The audit refunds 2 and `settle` pops the key; its next read applies the new
`acquire`, then the audit's own `leaked` row, which closes that key - the new holder's entry. Its token leaves
`outstanding` with no refund: vault 2 of 3, and the controller's `final` row reads `balanced: false`, `debt 0`,
`outstanding 0` - "names 0 of a 1 shortfall". Present before `UX-1532`.

## Decomposition

surfaces: `_HolderTail._apply` and `settle`, `PoolController.audit_leaks` in `tools/jobserver/pool.py`
guards: `test_1533_a_host_pid_reused_while_the_audit_refunds_it_loses_the_new_holder` asserts the harness's
`Violation` today; it turns red once fixed and becomes the guard
gap: a `leaked` row closes the key, not the acquire it refunded
track: bounded; the Required Fix proposes how a closing row names the acquire it closes

## Required Fix

In `tools/jobserver/pool.py`, a `leaked` row closes only the holder the audit refunded, never an `acquire` the
tail read after the audit judged that holder - for instance the `leaked` row carries the ledger offset of the
`acquire` it refunds, and `_HolderTail._apply` closes a key only when its entry is that acquire.

## Out of Scope

A sandbox key reused whole (`UX-1534`); the key itself (`UX-1534`'s proposal).

## Acceptance Test

The schedule in `test_1533_...` (audit parked at its refund write, a reused pid acquires 1 and dies) refunds 3
and the final row reads balanced; the test flips from expecting the `Violation` to asserting vault 3.
Mutation: close the key whatever acquire it holds (red).

## Outcome
