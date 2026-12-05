# UX-1584: a relay row costs every hold open on its key, in both readers

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1552` | **Found by:** the round-185 breaker on `99a3ac233` (`scale.py`, `scale_close.py`), 2026-12-04; Codex on PR 374 (P2, `audit.py:112`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_relay_row_costs_the_holds_it_closes.py`, `tests/unit/test_the_holder_tail_reads_the_identity_it_checked.py`, `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py`

## Motivation

`UX-1552` keeps each one-token relay acquire as a hold. Each row then costs O(H), H the holds open on its key:
`_HolderTail._sync` sums every hold, `holds + [hold]` copies the list, and `_Pairing.take` rebuilds `held[:]`.
The breaker's readings, one adaptive relay holding H one-token holds (round-185 scratchpad `brk185/`):

```text
reader / case                                   before      99a3ac233   (the breaker's baseline)
_HolderTail.refresh, H=2048, 100k rows            0.34 s      6.31 s
summarize_jobserver_holds, H=2048, 100k rows      1.53 s     20.51 s
one `closed` row over 4096 holds (BORROW_MAX)     0.01 s      0.35 s
$ python3 scale.py 2048 100000; python3 scale_close.py 4096    # from a worktree root
```

## Decomposition

surfaces: `_HolderTail._apply`/`_sync` in `tools/jobserver/audit.py`, `_Pairing.take` in `tools/jobserver/ledger.py`
guards: a relay row's cost in each reader, bounded against H
gap: per-row work linear in the holds open on the row's key
track: judgement (a running total per key and an index per element, or relay rows kept as one counted hold)

## Required Fix

A relay row costs each reader O(1) amortized, whatever H; a `closed` row costs O(holds it closes).

## Out of Scope

The non-relay paths, where H is one or two; the readers' agreement (`UX-1552`, `UX-1583`).

## Acceptance Test

`scale.py 2048 100000` within 2x of the baseline reading in both readers, on the same machine. Mutation: `_sync`
sums the list again (red).

## Outcome (round 195, 2026-12-04) — 🟢 Done

**Premise:** held — each relay row cost every hold open on its key, in both readers.

### The gap, measured

```text
# scale.py / scale_close.py rebuilt from the Motivation (scratchpad): one `subpool` key, H one-token holds, then
# N rows alternating its acquire 1 / release 1; one `closed` row (tokens 4096, `of`) over 4096 holds. CPU seconds.
$ python3 scale.py <tree> 2048 100000            # _HolderTail.refresh   summarize_jobserver_holds
f7d9be53 (before UX-1552)                                 4.89 s                  1.13 s
02686548 (base)                                           4.90 s                 15.06 s
02686548, H=16                                            0.31 s                  1.39 s
$ python3 scale_close.py <tree> 4096             # one closed row: _HolderTail   _Pairing.take
02686548 (base)                                           0.062 s                 0.035 s
$ python3 -m pytest -n 2 -q tests/unit/test_a_relay_row_costs_the_holds_it_closes.py    # this guard, base readers
E   AssertionError: 20000 relay rows: 0.053 s over 16 holds, 1.753 s over 4096
E   AssertionError: 20000 closed rows: 0.073 s over 16 holds, 4.095 s over 4096
```

The tail read 4.89 s before `UX-1552` too (`UX-1543`), the row's 0.34 s not reproduced; H=16 stands for O(1).

### After

```text
$ python3 scale.py <tree> 2048 100000; python3 scale.py <tree> 16 100000; python3 scale_close.py <tree> 4096
H=2048 N=100000  _HolderTail.refresh 0.35 s  summarize_jobserver_holds 1.31 s
H=16 N=100000  _HolderTail.refresh 0.32 s  summarize_jobserver_holds 1.23 s
H=4096  one closed row: _HolderTail 0.001 s  _Pairing.take 0.002 s
# the guard's readings, 20000 rows, min of 3, CPU: 4096 holds over 16
_tail relay 1.03  closed 1.01  leaked 1.00   _pairing relay 0.98  closed 1.08  leaked 1.00
```

`audit._Open` keeps a key's holds per acquire `element`, each an `OrderedDict` by `seq`, and their token sum:
acquire appends, release pops the newest, a closing row walks its `of` element's oldest holds and
stops. `holds` is a property over it. `_state` keeps only what `_restart` keeps (outstanding, malformed): a
restore is always followed by a restart, so the holds are never copied. `_Pairing.opens` is `{holder: {element:
OrderedDict}}` in the order taken; a release reads its newest lazily. Both readers within 2x of base at H=16.

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| A1 | `_sync` sums the key's holds again | `[holder-tail-relay, -closed, -leaked]`; 3 failed, 3 passed |
| A2 | a relay release lists every hold (`list(_newest_first(...))`) | `[pairing-relay]`; 1 failed, 5 passed |
| A3 | the tail scopes an `of` close over every hold | `[holder-tail-closed, -leaked]`; 2 failed, 4 passed |
| A4 | the pairing scopes an `of` close over every hold | `[pairing-closed, -leaked]`; 2 failed, 4 passed |

`_restore` dropping `outstanding` reddens `test_contents_replaced_between_the_check_and_the_read_are_read_whole`.

### Review (round 195): verifier F3, F4, F5, the breaker's E=2048

```text
$ python3 scale_e.py <tree> 2048 100000 E    # scale.py, the H holds over E elements of one key; CPU s, tail / summary
E      02686548 (base)    6a9981dc (merged)    after
1      4.86 / 14.66       0.34 / 1.22          0.31 / 1.20
16     4.82 / 14.70       0.66 / 2.32          0.31 / 1.18
128    4.82 / 14.17       2.62 / 7.62          0.31 / 1.20
2048   4.73 / 14.65       33.19 / 284.03       0.31 / 1.21
```

F3: `_Open` heaps `(-seq, element)`, a dropped hold's entry popped on top, rebuilt past twice the holds;
`_Pairing.order` is `{holder: {n: element}}`, a release reading it from the end; the guard adds an element each.
F4: `_Open.drop` drops the hold itself, never another of its `seq`, as base did. F5: `malformed` guarded.

| # | mutation | reddened |
|---|---|---|
| R1 | `_Open.newest` a max over the elements | `[holder-tail-{relay,closed,leaked}-an-element-each]`: 3 failed, 9 passed (relay 0.119 s, 13.799 s) |
| R2 | a release's newest first a merge over the elements | `[pairing-relay-an-element-each]`: 1 failed, 5 passed (0.115 s, 53.867 s) |
| R3 | `drop` matches by `seq` alone | `test_a_group_read_before_a_relay_release_shrank_its_hold_closes_nothing`: 1 failed |
| R4 | `_restore` keeps the read's `malformed` | `test_a_malformed_line_read_past_the_check_is_not_counted_after_the_start_over`: 1 failed |

### Deviation from the Required Fix

A `shortfall` remainder goes first in its element; a closing row with no `of` still merges every element (unguarded).

```text
$ make lint
1236 files already formatted
```
