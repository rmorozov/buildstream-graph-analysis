# UX-1533: a host pid reused while the audit refunds it loses the new holder's tokens

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1532` | **Found by:** the round-182 opus verifier of UX-1532 (probe P5) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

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

## Outcome (round 185, 2026-12-04) — 🟢 Done

**Premise:** held — the audit's own `leaked` row closed the reused pid's later `acquire`: vault 2 of 3.

### The gap, measured

```text
# at 096c0fd03's tools/jobserver/{audit,controller,broker}.py, this commit's test file
$ python3 -m pytest -n 1 -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py -k "never_closes_an_acquire or through_its_seq"
E   tests.jobserver_harness.Violation: a controller final row names 0 of a 1 shortfall; ...
E   TypeError: unsupported operand type(s) for |: 'dict' and 'NoneType'
2 failed in 0.75s
```

The harness schedule (audit parked at its refund write, the pid reused for an `acquire` of 1 that dies) loses
the new holder's token; the row-level test has no `seq` to read at base (`settle` returned None).

### After

```text
$ python3 -m pytest -n 2 -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py
94 passed in 2.74s
$ python3 -m tests.jobserver_harness 0 3000
0 red of 3000
```

`_HolderTail.holds` keeps each key's open acquires oldest first, each with `seq` (the ledger's acquire rows
read through it); `settle` returns `{"seq": n}`, which the controller's and broker's `leaked` rows and the
broker's `closed` row carry. A closing row closes the holds through its `seq` (all of them on a row without
one), so the pinned schedule refunds 2 then 1: vault 3, final row balanced, `leaked` tokens `[2, 1]`. The
pin is now `test_a_leaked_row_never_closes_an_acquire_its_audit_had_not_read`; the auditing tail and a fresh
one agree on the same ledger (`test_a_leaked_row_closes_the_acquires_through_its_seq_in_every_reader`).

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| A1 | a closing row closes the key whatever acquire it holds (`reach = holds[-1][0]`) | both new tests; 2 failed, 92 passed |
| A2 | UX-1532 Q1 again: every acquire overwrites (`if True:`) | `..._keeps_its_tokens_owed`, `test_two_dead_holders_...`; 2 failed, 92 passed |
| A3 | UX-1532 Q3 again: a sandbox key merges (`if False:`) | `..._repaid_by_its_exit_alone`, the `UX-1534` pin; 2 failed, 92 passed |

A2 and A3 re-run UX-1532's guards on the new hold list: neither lost its discrimination.

### Deviation from the Required Fix

The identity is the ledger's acquire count (`seq`), not a byte offset: `_take`, which splits the rows, is
another lane's this round, and a count is the same in a reader that starts from offset 0.

```text
$ make lint
clean: 628 finding(s) match tests/quality_baseline.json
```
