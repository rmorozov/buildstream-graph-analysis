# UX-1723: a stop audit that cannot read the ledger lets the controller book a dead holder live

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the round-195 breaker, finding 2 (`brk/test_zz_brk_eio.py`, round-195 scratchpad; walk seed 12444) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`PoolController.stop` audits once more before its final row (`audit_leaks`, `UX-1462`). When that audit's ledger
open fails, it refunds nothing; `_write_final`'s own refresh then reads the killed holder's acquire as a live one,
`outstanding`, and vault + outstanding == pool reads balanced - with the dead holder's token lost from the vault.
Pre-existing, the breaker read: round 195 does not touch `controller.py`.

```text
# brk/test_zz_brk_eio.py: solo harness, ceiling 10; a client takes 1, writes its acquire, is killed;
# stop(fault=EIO at the first `open` in `refresh`); at track-b2
Violation: a controller final row says balanced, vault 8, pool 9
$ seedtrace.py <tree> 12444                    # the walk, at track-b2
12444 Violation a controller final row says balanced, vault 8, pool 9
```

## Decomposition

surfaces: `PoolController.stop` and `_write_final` in `tools/jobserver/controller.py`
guards: the breaker's schedule; a stop audit whose ledger read fails, then a final row that reads it
gap: the final row's refresh is not the audit's: a holder no audit judged reads as live
track: judgement — re-audit at the final row, or read the books unknown (`balanced: None`) when the stop audit read nothing

## Required Fix

A controller final row never reads balanced when the stop audit did not read the ledger it books: either the final
row's read is audited too, or the verdict is None with a reason.

## Out of Scope

The broker's final row (its own audit, `UX-1462`); a holder whose acquire row was erased (`UX-1643`).

## Acceptance Test

`brk/test_zz_brk_eio.py`'s schedule as a unit test: the controller final row reads balanced False or None with an
`unknown` reason, never True; walk seed 12444 green. Mutation: the stop audit's failed read ignored again (red).

## Outcome
