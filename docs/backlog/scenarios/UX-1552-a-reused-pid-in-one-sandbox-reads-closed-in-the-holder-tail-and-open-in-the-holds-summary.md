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

### Review hold (verifier F1, F2; at 599318655, this tree merged with track B)

```text
$ python3 -m pytest -n 2 -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py   # new tests, old code
E   tests.jobserver_harness.Violation: _audit_wrapper_leaks refunded 3 for ('E', 'o.bst'), which lost 0
E   AssertionError: assert {'a.bst': 1} == {'b.bst': 1}       # r1: the summary keeps a.bst's hold open, not b.bst's
7 failed, 112 passed in 4.25s
# after
121 passed in 4.40s     # with tests/unit/test_a_dead_vault_holders_..._leaves_the_books.py
$ python3 -m tests.jobserver_harness 0 4500; python3 -m tests.jobserver_harness 4500 9000
0 red of 4500
0 red of 4500
```

F1 (seed 5191, `r6.py`): an audit refunded every hold on a reused key under its newest's element, the earlier
sandbox's untagged hold its exit refund had paid included. It now refunds the newest hold's `element` alone
(`_HolderTail.scope`). F2 (`r1.py`, `probe52.py`): a `closed` row's count reached another sandbox's older hold.
Each closing row now carries `of`, the `element` its holds' acquires carried; the tail (`audit._closing`) and
the summary (`_Pairing.take`) close only holds of that element, and a sandbox exit writes one row per element.
Pinned: `test_an_audit_refunds_a_reused_keys_newest_element_alone` (r6, three readers),
`test_a_proxied_sandboxs_untagged_holder_is_never_refunded_into_the_next_sandbox` (seed 5191's shape), and
`test_a_sandbox_exits_closed_rows_leave_the_same_holds_open_in_every_reader` (r1, probe52, in order; one exit or
both: the broker's tail, a fresh tail and the summary agree). Seed 5191 itself is green at 599318655: the merge
moved its trajectory.

### Mutations verified red and reverted (7; 121 tests)

| # | mutation | reddened |
|---|---|---|
| A1 | the tail closes the whole key (`if True else _covered(`) | `test_a_closed_rows_token_count_closes_the_same_holds_in_both_readers`; 1 failed |
| A2 | a sandbox exit closes by the key's newest hold's element | 3 of the F2 cases, `..._repaid_by_its_exit_alone`; 4 failed |
| A3 | UX-1532's overwrite back on a sandbox key | the new test; 1 failed, 97 passed (before F1/F2) |
| A4 | UX-1532 Q1: every acquire overwrites | `..._keeps_its_tokens_owed`, `test_two_dead_holders_...`, the new test; 3 failed, 95 passed (before) |
| F1 | the audit refunds every hold on the key (`scope` returns them all) | both F1 tests; 2 failed |
| F2a | the tail ignores `of` | the r6 test, 4 F2 cases; 5 failed |
| F2b | the summary ignores `of` | 3 F2 cases; 3 failed |

### Deviation from the Required Fix

Closing rows carry `of`, beyond the Required Fix's token count: the count alone reached another sandbox's hold.
A key whose newest hold is untagged in a namespace hides its earlier holds from the audit until it closes.

```text
$ make lint
1199 files already formatted
```
