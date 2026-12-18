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

### After (the walks and test counts are the reviews', below)

Every key keeps its acquires as holds, oldest first; a `leaked` or `closed` row closes the oldest its `tokens`
cover through its `seq`, at least one (`ledger._Pairing`'s rule); a `shortfall` closes all, owing the rest. UX-1532's
Q3 moved: a sandbox exit closes exactly its own holds on a key (`Broker._closed_tail`, `_HolderTail.close`).

### Review hold (verifier F1, F2; at 599318655, this tree merged with track B)

```text
$ python3 -m pytest -n 2 -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py   # new tests, old code
E   tests.jobserver_harness.Violation: _audit_wrapper_leaks refunded 3 for ('E', 'o.bst'), which lost 0
E   AssertionError: assert {'a.bst': 1} == {'b.bst': 1}       # r1: the summary keeps a.bst's hold open, not b.bst's
7 failed, 112 passed in 4.25s
$ python3 -m tests.jobserver_harness 0 4500; python3 -m tests.jobserver_harness 4500 9000    # after
0 red of 4500
0 red of 4500
```

F1 (seed 5191, `r6.py`): an audit refunded every hold on a reused key under the newest's element, an untagged
hold another sandbox's exit refund had paid included; each element's holds are now refunded apart. F2 (`r1.py`,
`probe52.py`): a `closed` row's count reached another sandbox's older hold; each closing row carries `of`, its
holds' acquire `element`, and the tail (`audit._closing`) and the summary (`_Pairing.take`) close only those.
Pinned: `test_an_audit_refunds_a_reused_keys_newest_element_alone` (r6), `..._never_refunded_into_the_next_sandbox`
(seed 5191's shape; the seed itself is green after the merge), `test_a_sandbox_exits_closed_rows_leave_the_same_holds_open_in_every_reader`.

### Breaker (round 185, on 99a3ac233): the stop's audit refunded one element alone

```text
$ python3 finalscope.py    # brk185/: a.bst's 2 then b.bst's 1, both dead, one start-less sandbox key; stop
{'event': 'leaked', 'tokens': 1, 'of': 'b.bst'}
{'event': 'final', 'vault': 3, 'outstanding': 2, 'debt': 0, 'balanced': True}     # at 99a3ac233
{'event': 'leaked', 'tokens': 1, 'of': 'b.bst'}
{'event': 'leaked', 'tokens': 2, 'of': 'a.bst'}
{'event': 'final', 'vault': 5, 'outstanding': 0, 'debt': 0, 'balanced': True}     # after
$ python3 -m tests.jobserver_harness 0 3000; python3 -m tests.jobserver_harness 3000 6000
0 red of 3000
0 red of 3000
```

`_gone_holders` yields one entry per element on a dead key (`_HolderTail.scopes`, newest first); `settle` takes
its `of`, and a partial refund's debt adds up per key. The broker still skips an element it cannot place, F1's.
Pinned: `test_a_stop_refunds_every_dead_element_on_a_reused_key` (finalscope's rows). F3 below: one scope only.

### Mutations verified red and reverted (8)

| # | mutation | reddened |
|---|---|---|
| A1 | the tail closes the whole key (`if True else _covered(`) | `test_a_closed_rows_token_count_closes_the_same_holds_in_both_readers`; 1 failed |
| A2 | a sandbox exit closes by the key's newest hold's element | 3 of the F2 cases, `..._repaid_by_its_exit_alone`; 4 failed |
| A3 | UX-1532's overwrite back on a sandbox key | the new test; 1 failed, 97 passed (before F1/F2) |
| A4 | UX-1532 Q1: every acquire overwrites | `..._keeps_its_tokens_owed`, `test_two_dead_holders_...`, the new test; 3 failed, 95 passed (before) |
| F1 | the audit refunds every hold on the key (`scope` returns them all) | both F1 tests; 2 failed |
| F2a | the tail ignores `of` | the r6 test, 4 F2 cases; 5 failed |
| F2b | the summary ignores `of` | 3 F2 cases; 3 failed |
| F3 | the audit yields the newest element alone (`scopes(key)[:1]`) | `test_a_stop_refunds_every_dead_element_on_a_reused_key`; 1 failed, 122 passed |

### Deviation from the Required Fix

Closing rows carry `of`, beyond the Required Fix's token count: the count alone reached another sandbox's hold.
A key whose newest hold is untagged in a namespace hides its earlier holds from the audit until it closes.

```text
$ make lint
1199 files already formatted
```
