# UX-1722: a wrapper audit's shortfall leaves the two readers apart

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1585` | **Found by:** the round-195 verifier, F2 (`shortfall_reach.py`, `test_rc_attack.py`, round-195 scratchpad) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_wrapper_audits_shortfall_leaves_both_readers_one_open_hold.py

## Motivation

A wrapper audit's `leaked` row with a `shortfall` (the vault took less than the dead holder owed) closes the hold in
`audit._HolderTail` and re-opens the unpaid rest (`_closing`, `UX-1457`); `ledger._Pairing` ignores `shortfall`
and closes the hold whole. The report and the auditing tail then name different open holds. Same at `02686548`.

```text
# f2.py (round-195 scratchpad agent-a39bbd77ca645893d): acquire 3, then
# {"event": "leaked", "tokens": 1, "seq": 1, "of": "a.bst", "shortfall": 2} on its key; track-b2 and 02686548 alike
tail outstanding {(5, '300', 'pid:[9]'): ('make', 2, 'a.bst')} holds {(5, '300', 'pid:[9]'): [(1, 2, 'make', 'a.bst')]}
pairing open []
```

The walk never writes one: `shortfall_reach.py` over seeds 0-600 counted 17 `shortfall` rows, every one a
sandbox exit's (`pid` null), so `readers_check` (`UX-1585`) cannot reach it.

## Decomposition

surfaces: `_Pairing.take` in `tools/jobserver/ledger.py`
guards: a wrapper audit's `leaked` row with a `shortfall`, in both readers
gap: `_Pairing` reads `tokens` and `of`, never `shortfall`
track: bounded

## Decision

The architect's, round 202, 2026-12-05, on main 973fd4d6.

```text
Route:     in `_Pairing.take`, a `leaked` row with an int `shortfall` > 0 covers `tokens + shortfall` (what the writer
           owed, the holds through `seq`); the rest stays open as `(*hold[:3], shortfall)` under a fresh `n`, moved
           first in `owners[own]` and `order[holder]`. About 9 lines; f2 pairing reads one 2-token hold on acquire 1,
           as both tails do.
Rejected:  honouring `seq` in the pairing (its acquire numbering skips zero-token and malformed acquires, the tail
           counts them, so `seq` would close the wrong holds).
Files:     tools/jobserver/ledger.py (`_Pairing.take`),
           tests/unit/test_a_wrapper_audits_shortfall_leaves_both_readers_one_open_hold.py
Guard:     f2's two rows: the incremental tail, a fresh tail and `_paired_holds`' end name one open 2-token hold on
           acquire 1; f2b: two holds then a later acquire, the open-hold order equal in both readers.
Mutation:  remove the `+ short` and the reopen block: `pairing open []` (red).
Class:     product
Invariant: the two readers name the same open holds per key (`readers_check`, UX-1585); the walk cannot write a
           wrapper-audit shortfall, so the guard is a scenario.
Split:     readers track B, in parallel with track A.
```

## Required Fix

`_Pairing.take` (`tools/jobserver/ledger.py`) keeps a `shortfall`'s unpaid rest open, as `_closing` does: the holds
through `seq` closed, the rest one hold first among its element's.

## Out of Scope

A sandbox exit's `shortfall` (`pid` null, no holder key); the harness writing a wrapper-audit shortfall.

## Acceptance Test

`f2.py`'s two rows: the tail, a fresh tail and `_paired_holds`' end name the same open hold, 2 tokens. Mutation:
`_Pairing` ignores `shortfall` again (red).

## Outcome (round 202, 2026-12-05)

**Premise:** held — the pairing closes a `shortfall`'s hold whole, and the tail names the unpaid rest open.

### The gap, measured

`python3 -I f2.py <tree> <dir>` and `f2b.py` on main `973fd4d6`:

```text
f2  main: tail {(5, '300', 'pid:[9]'): ('make', 2, 'a.bst')}  fresh {…same…}  pairing open []
f2b main: tail {…: [(2, 2, 'make', 'a.bst'), (3, 1, 'make', 'a.bst')]}  pairing [(1, 2), (2, 1)]
case 1 on 4c626e1b7 (acquire b 3, acquire a 2, leaked of a seq 2 tokens 0 shortfall 2, release 1): tail [(1,3)], pairing [(2,2)]
```

f2 is the gap. f2b agrees on main only by coincidence: the old pairing closes the 1-token hold and leaves the 2-token
hold open, which is the same open set the tail reports.

### After

```text
f2  after: tail {…('make', 2, 'a.bst')}  fresh {…same…}  pairing open one 2-token hold on acquire 1
f2 summarize_jobserver_holds by_tool make: audited 0, open 1 (the rest is open, not also audited)
f2b after: tail [(2, 2), (3, 1)] = pairing [(2, 2), (3, 1)];  case 1 and case 2: tail = pairing (guard)
fixture I (no seq): tail [(2, 1)] = pairing [(2, 1)], summary (1, 1), main's answer
```

`tests/unit/test_a_long_ledger_reports_in_bounded_memory.py` (round 184, `[leaked]`, `(audited, open) == (2, 1)`) passes.
The first draft (the prototype hunk, which yielded the reopened hold as a close) gave `(3, 1)`, red in the first
touching run.

Writer-shaped sweep (`diff2.py`, release rows allowed, `exact`, 1500 ledgers): seed 7 4 diverging before, 0 after;
seed 11 0 after.

Fixtures (`fx.py`, tail / pairing, sorted): A seq 3, 3 holds, shortfall 1: `[(3,1)]` / `[(2,1),(3,1)]` differ;
B no seq, 3 holds: agree; C, D, E: agree; F seq 1, 2 holds, tokens 1 shortfall 2: `[(1,2),(2,2)]` / `[(2,2)]` differ;
H bool shortfall: `[(3,True)]` / `[(2,1),(3,1)]` differ.

### Mutations verified red and reverted (6)

Each applied to the worktree's `ledger.py`; counts are `python3 -m pytest -q` on the 6-test guard file, then restored
from a clean copy (`cmp` equal) and rerun green (`6 passed`).

| # | mutation | reddened |
|---|---|---|
| A1 | `+ short` and the reopen block removed (the named mutation) | 4 failed: f2, case 1, case 2, fixture I; 2 passed (f2b, E) |
| A2 | `+ short` removed only | 2 failed: f2b, E; f2 green |
| A3 | reopen block removed only | 6 failed |
| A4 | the rest not placed in `order` | 1 failed: case 1 `([(1, 3)], [(2, 2)])`; case 2 green |
| A5 | reopened hold yielded as a `close` too | 2 failed: f2 `(1, 1) == (0, 1)`, fixture I |
| A6 | no-`seq` rule removed | 1 failed: fixture I `([(2, 1)], [(1, 1), (2, 1)])` |

On the committed `4c626e1b7` (fresh `n` at the front, no no-`seq` rule): 2 failed, case 1 and fixture I. Case 2 and E
are controls: case 2's release closes the newest hold under either placement; E does not witness placement.

### Residual (writer cannot emit; no code)

Fixtures A and F (`tokens` + `shortfall` short of the holds through `seq`) and H (bool `shortfall`): the tail closes
through `seq`, the pairing closes what the tokens cover, so the readers name different holds. The `audit.py`
`_closing`/`_covered` comments claim agreement under `_Pairing`'s rule; that holds for writer-shaped rows only.
`audit.py` is not edited in this track.

### Deviation from the Decision

The Decision's Route ("moved first in `owners[own]` and `order[holder]`") changes in three measured ways: (1) the rest
keeps its acquire's `n`, inserted in `n` order, not a fresh `n` at the front (case 1); (2) the reopened hold is not
yielded as a `close` (A5); (3) a `shortfall` row without a `seq` closes every hold of its `of` element, as the tail
reads it (fixture I). Rejected line stands: the pairing covers by tokens, not `seq`, and the residual above is that
choice. `_closing_holds` is extracted (C901 `take` 11 > 10 otherwise). `ledger.py` 1197 -> 1221 lines (adopted 1223).

```text
make test-touching (niced): 64 file(s) selected (39 census + 25 naming the change) · 3705 passed, 4 skipped, 1 warning in 649.69s (0:10:49)
make lint: exit 0 (ruff check, ruff format --check 1268 files, dev_baseline --check, pymarkdown)
```
