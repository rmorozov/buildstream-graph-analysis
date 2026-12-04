# UX-1552: a reused pid in one sandbox reads closed in the holder tail and open in the holds summary

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1532` | **Found by:** the round-184 breaker pass 2 (suspect S1, ledger rows only) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py`

## Motivation

Two readers of one ledger disagree on a sandbox key whose pid was reused. `reuse.py` (round-184 scratchpad) writes,
for one sandbox key: acquire 1 (holder SIGKILLed), acquire 1 (pid reused), `closed` tokens 1:

```text
_HolderTail outstanding {}    summarize_jobserver_holds audited 1 open 1
```

`UX-1532` lets the second acquire overwrite the key, and its Q3 mutation reddens if sandbox keys merge. Not
reproduced on a real pid wrap.

## Decomposition

surfaces: `_HolderTail` and `summarize_jobserver_holds` in `tools/jobserver/`
guards: the two readers agree on the reuse sequence
gap: whole-key close vs token-count pairing
track: judgement

## Required Fix

Default taken (reversible, round 184): the `closed` row's token count decides in both readers. It closes holds on
the key oldest first up to its count; a remainder stays open and reads as a leak. `UX-1532`'s Q3 still holds.

## Out of Scope

A real pid wrap inside a sandbox; `UX-1547`'s other-euid holder.

## Acceptance Test

`reuse.py`'s three rows: both readers report one open hold. Mutation: the tail closes the whole key (red).

## Outcome

## Outcome (round 185, 2026-12-04) — 🟢 Done

**Premise:** held — the two readers disagreed on `reuse.py`'s three rows.

### The gap, measured

```text
# at f7d9be537 (UX-1534), this commit's test
$ python3 -m pytest -n 1 -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py -k token_count_closes
E   AssertionError: assert {} == {(5, '300', '..., 1, 'a.bst')}
```

`_HolderTail` let the second `acquire` overwrite the sandbox key and the `closed` row popped it: no hold open,
where `summarize_jobserver_holds` reads audited 1, open 1.

### After

```text
$ python3 -m pytest -n 2 -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py tests/unit/test_the_closed_index_reads_as_one.py
107 passed in 12.70s
$ python3 -m tests.jobserver_harness 0 3000
0 red of 3000
```

Every key keeps its acquires as holds, oldest first; a `leaked` or `closed` row closes the oldest its `tokens`
cover through its `seq`, at least one (`audit._covered`, `ledger._Pairing`'s rule), and a `shortfall` still
closes all and leaves that much owed. Both readers now report one open hold. UX-1532's Q3 protection moved:
a sandbox exit's `closed` rows close exactly that sandbox's holds on a key (`Broker._closed_tail` by each
hold's element, `_HolderTail.close`), so a reused key's later holder is never closed, nor its earlier one
refunded twice.

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| A1 | the tail closes the whole key (`if True else _covered(`) | `test_a_closed_rows_token_count_closes_the_same_holds_in_both_readers`; 1 failed, 97 passed |
| A2 | UX-1532 Q3's analogue: a sandbox exit closes by the key's newest hold's element | `..._repaid_by_its_exit_alone`, "refunded ... in b.bst: a live holder"; 1 failed, 97 passed |
| A3 | UX-1532's overwrite back on a sandbox key | the new test; 1 failed, 97 passed |
| A4 | UX-1532 Q1: every acquire overwrites | `..._keeps_its_tokens_owed`, `test_two_dead_holders_...`, the new test; 3 failed, 95 passed |

### Deviation from the Required Fix

None. A sandbox exit whose holds on a reused key are not the oldest writes a count other readers apply to the
older holds: start-less rows only, since `UX-1534` keys such holders apart.

```text
$ make lint
1199 files already formatted
```
