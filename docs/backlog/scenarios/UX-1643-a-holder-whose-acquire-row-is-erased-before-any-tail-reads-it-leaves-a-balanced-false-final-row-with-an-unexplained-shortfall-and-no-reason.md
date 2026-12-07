# UX-1643: a holder whose acquire row is erased before any tail reads it leaves a balanced:False final row with an unexplained shortfall and no reason

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1640` | **Found by:** the round-191 breaker on bfe589739 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_acquire_erased_before_any_read_leaves_the_books_unknown.py`, `tests/unit/test_each_breaker_find_replays_under_the_harness.py::test_1643_an_acquire_truncated_before_any_tail_read_it_is_counted_erased`

## Motivation

A host wrapper takes 2 tokens and acquires; the ledger is truncated or rotated before the audit's tail reads that row;
the wrapper is killed. No tail ever held it, so nothing restarts and nothing is dropped (`UX-1642` is the tail that
read it and started over). The final row reads `balanced: False`, names no holder and gives no reason:

```text
$ python3 -m pytest -q tests/unit/test_each_breaker_find_replays_under_the_harness.py -k 1643
a controller final row names 0 of a 2 shortfall      (truncate and rotate both)
$ python3 -m tests.jobserver_harness A B --release UX-1643    (A-B = 0-250, 250-500, 500-750, 750-1000)
14 red of 1000: 12 a controller, 2 a broker final row names N of an N shortfall
```

The `UX-1640` walk excused it under `UX-1642`'s keep-out (an acquire row in a replaced ledger). With `UX-1642`'s
fix-shaped tail (a restart reads the books unknown) and `UX-1642` released, the walk is 0 red of 1000; releasing
`UX-1643` too reddens seeds 974 (`names 0 of a 4 shortfall`) and 989 (`names 1 of a 6 shortfall`).

## Decomposition

surfaces: `tools/jobserver/audit.py` (the final row's verdict), the controller's and broker's final rows
guards: both `test_1643_*` pins, flipped; the walk with its keep-out released
gap: a shortfall the named debt, lent and outstanding do not cover is read as `False` with no reason
track: judgement

## Required Fix

A final row whose vault shortfall its named holders do not cover withholds `balanced` and names the unexplained
shortfall in `unknown`, rather than reading `False` with nothing named.

## Out of Scope

A tail that read the acquire and started over (`UX-1642`). Recovering the erased row.

## Acceptance Test

Both `test_1643_*` cases flip from pins to guards, and the walk with `UX-1643` released is green over seeds 0-999.

## Outcome (round 196, 2026-12-04) — 🟢 Done

**Premise:** held — a truncate to the size the tail had read (0 before its first read) erases an unread acquire, and
the final row read `balanced: false` naming nothing. Round 187 closed rotate (a restart); this closes truncate.

### The gap, measured

```text
$ python3 p1643.py   # dead wrapper took 2; `truncate`: its acquire appended, ledger truncated to 0, no read before; at 02686548
controller truncate {'vault': 2, 'pool': 4, 'balanced': False, 'unknown': None, 'erased': None}
controller none {'vault': 2, 'pool': 4, 'balanced': False, 'unknown': None, 'erased': None}
broker truncate {'vault': 2, 'pool': 4, 'balanced': False, 'unknown': None, 'erased': None}
broker none {'vault': 2, 'pool': 4, 'balanced': False, 'unknown': None, 'erased': None}
$ python3 -m tests.jobserver_harness 974 975 --release UX-1643
974 Violation: a controller final row names 0 of a 4 shortfall
```

The erased row (`truncate`) and a token taken with no row (`none`) read the same: nothing in the file tells them apart.

### After

```text
$ python3 p1643.py   # this commit
controller truncate {'vault': 2, 'pool': 4, 'balanced': None, 'unknown': 'the ledger lost acquire rows its writers counted: its holders are uncounted', 'erased': 1}
controller none {'vault': 2, 'pool': 4, 'balanced': False, 'unknown': None, 'erased': None}
broker truncate {'vault': 2, 'pool': 4, 'balanced': None, 'unknown': '...counted: its holders are uncounted', 'erased': 1}
broker none {'vault': 2, 'pool': 4, 'balanced': False, 'unknown': None, 'erased': None}
$ python3 -m tests.jobserver_harness A B   # kept_out now empty; four runs
0 red of 250 (x4: 0-1000)   0 red of 750 (1000-1750, 2500-3250, 3250-4000)   1 red of 750 (1750-2500: seed 2356)
```

Every writer of a landed `acquire` row appends one byte to `<ledger>.acquires` (`_io._count_acquire`, `token.c`
`count_acquire`); the controller reads that count before its last tail read, and a count above the rows parsed, with
no restart, is `erased`. The broker's row reads the controller's. Seed 2356 reds identically at `02686548` (a books
sum, not a final row): filed as `UX-1730`.

### Mutations verified red and reverted (5)

| # | mutation | reddened |
|---|---|---|
| A1 | `_append_row` writes no count | `[truncate-controller]`, `[truncate-broker]`: 2 failed |
| A2 | `token.c` writes no count | `test_the_real_helper_counts_each_acquire_row_it_landed`: 1 failed |
| A3 | `_erased` returns `{}` | both truncate cases and the harness pin: 3 failed |
| A4 | broker `erased = False` | `[truncate-broker]`: 1 failed |
| A5 | `_acquires_landed` follows a link (`os.stat`) | `test_a_link_planted_at_the_count_is_no_count`: 1 failed |

`test_a_token_taken_with_no_row_still_reads_unbalanced` is the opposite direction: it holds `false` for `none`.
A5 is the round-196 breaker's find (a planted link read 4999 erased). A broker term reading its own tail's count survived every mutation (a truncate after the controller's row erases that
row, so `pool` is unknown first) and was dropped.

### Deviation from the Required Fix

Withholding on any unexplained shortfall reddened 4 standing guards (`test_a_token_an_unlogged_client_kept_unbalances_the_books`,
`test_a_release_row_whose_bytes_never_went_back_reads_unbalanced` x2, the pin): a token taken with no row must read
`false` (`UX-1462`). The verdict is withheld only for a counted erasure. `_common.sh` writes no count (its rows carry
`tokens: 0`); a count that reads low is never an erasure.
