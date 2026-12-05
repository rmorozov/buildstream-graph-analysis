# UX-1665: truncating the ledger and its acquires count together leaves an unexplained False

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's deep breaker on e685ac37 (`both.py`, /mnt/project-files/steward-breaker-2026-12-04/brkc3/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_cut_acquire_count_still_names_the_erasure.py`, `tests/unit/test_an_acquire_erased_before_any_read_leaves_the_books_unknown.py`

## Motivation

`UX-1643` explains an erased acquire row by a count kept in `<ledger>.acquires`, in the same writable directory.
`both.py` (pool 3, a live client holding 2, vault 1): ledger truncated alone reads `balanced None`, unknown "the
ledger lost acquire rows...", erased 1 (correct); ledger and count truncated together read `balanced False`, unknown
None, outstanding 0, debt 0: a 2-token deficit with no reason, the pre-`UX-1643` behaviour.

## Decomposition

surfaces: the `.acquires` read in `tools/jobserver/audit.py` and the final row
guards: ledger alone, count alone, both truncated, count shrunk between reads
gap: a vanished count reads as no count
track: judgement — what the final row says when its witness is cut

## Decision

The architect's, round 202, 2026-12-05, on main 973fd4d6 (prototype /tmp/claude-0/arch-1665/tree2).

```text
Route:     (1) the witness exists only once a row is counted: `PoolController.__init__` unlinks `<ledger>.acquires` after
           its refusing open (UX-1664's refusal stays), and `_io._acquires_landed` returns `max(st_size, 1)` for a
           regular file, since only a landed acquire row creates it. (2) `_HolderTail.refresh` first reads
           `self.counted = max(self.counted, _acquires_landed(path))`, before the ledger, and `_erased` uses
           `max(landed, counted) - acquire_rows`. `both.py both`: `balanced None`, `_ERASED`, erased 1 (main: False).
           The existing reason is reused, `erased` stays an int, broker.py is unchanged.
Rejected:  a ctime/mtime witness (kernels before 6.13 tick per jiffy: flakes on CI); a mark byte (format change,
           `erased` null); a new "count cut" reason (broker.py and cli.md); nulling the books on any count cut.
Files:     tools/jobserver/_io.py, audit.py (`refresh`, `_erased`, `counted`), controller.py (`__init__`, +1 line),
           tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py (`_SITES` gains the unlink as setup),
           tests/unit/test_a_cut_acquire_count_still_names_the_erasure.py, tests/jobserver_harness.py (`_erase` also
           cuts or unlinks the count at p=0.5), docs/design/jobserver-protocol.md (no version bump).
Guard:     ledger alone (erased 1), count alone (True), both (None, `_ERASED`), count cut after a read whose ledger read
           hit EIO (None; main False); the walk: no final row with an erased acquire reads non-None.
Mutation:  `return info.st_size` (both.py red); `erased = landed - acquire_rows` (shrink.py red).
Class:     product
Invariant: the most count ever read is at most the acquire rows parsed since the tail's last restart, else `erased`.
Deviation: a count that went backwards is a reason only when rows it counted are missing; count cut alone with the
           ledger intact reads True, correctly.
```

## Required Fix

A count that went backwards or vanished between reads is itself a reason: the final row says the ledger was cut,
never `balanced False` with no reason.

## Out of Scope

A sandbox writing chosen bytes into the count.

## Acceptance Test

`both.py both`: `balanced None` with an unknown naming the cut. Mutation: ignore the count's shrink (red).

## Outcome (round 202, 2026-12-05) — 🟢 Done

**Premise:** held — the ledger and its count truncated together read `balanced False` with no reason.

### The gap, measured

```text
$ python3 -I both.py TREE TMP alone|both                  # at 0caa6b01 (UX-1723's commit)
alone pool 3 vault 1 live client holds 2 | final: {'balanced': None, 'unknown': 'the ledger lost acquire rows ...', 'erased': 1}
both pool 3 vault 1 live client holds 2 | final: {'balanced': False, 'unknown': None, 'outstanding': 0, 'erased': None}
$ python3 -I shrink.py TREE TMP     # the count read by a refresh whose ledger open hit EIO; then both cut, count unlinked
{'balanced': False, 'unknown': None, 'erased': None}
```

A count truncated to 0 read as no count, and one read once then unlinked was forgotten: a 2-token deficit, unexplained.

### After

```text
both pool 3 vault 1 live client holds 2 | final: {'balanced': None, 'unknown': 'the ledger lost acquire rows ...', 'erased': 1}
{'balanced': None, 'unknown': 'the ledger lost acquire rows its writers counted: its holders are uncounted', 'erased': 1}
$ python3 -m tests.jobserver_harness 0 2000      # `_erase` cuts or unlinks the count at p=0.5: pre-fix tree, this tree
1 red of 2000   974 Violation: a controller final row names 0 of a 2 shortfall
1 red of 2000   974 Violation: a controller final row names 0 of a 2 shortfall
$ python3 -m tests.jobserver_harness 0 2000      # this tree, the cut-before-any-read class labelled UX-1820, kept out
0 red of 2000
$ python3 -m tests.jobserver_harness 974 975 --release UX-1820
1 red of 1      974 Violation: a controller final row names 0 of a 2 shortfall
```

`PoolController.__init__` unlinks `<ledger>.acquires` after its refusing open, so a count present was made by a
counted row and reads at least 1; `_HolderTail.refresh` keeps `counted`, the most it ever read, before the ledger;
`_erased` reads `max(landed, counted)`. The guard's four cases: ledger alone `None`/erased 1, count alone `True`,
both `None`/erased 1, both after a refresh that read only the count `None`/erased 1. The unlink tolerates a count
a second controller on the same ledger unlinked first (verifier: the first raised `FileNotFoundError`).

### Mutations verified red and reverted (6)

| # | mutation | reddened |
|---|---|---|
| A1 | `_acquires_landed`: `return info.st_size` | `[both]`, `(False, None, None) == (None, ..., 1)`; 1 failed, 13 passed |
| A2 | `_erased`: `erased = landed - holders.acquire_rows` | `[both, after a refresh ...]` and the walk's per-client label case, "names 0 of a 2 shortfall"; 2 failed, 12 passed |
| A3 | `__init__`: drop the unlink (an empty count reads 1) | the four cases, the second controller, UX-1643's `test_a_token_taken_with_no_row_still_reads_unbalanced` x2; 7 failed, 7 passed |
| A4 | harness `_erase`: the UX-1820 label never set (`counted < 0`) | walk seed 974, "names 0 of a 2 shortfall"; 1 red of 1 |
| A5 | `__init__`: the unlink unguarded (`suppress` dropped) | the second controller; 1 failed, 5 passed |
| A6 | harness: the label per cut (`counted < size`), not per client byte | `('UX-1820', 'UX-1820') == ('UX-1643', 'UX-1820')`; 1 failed, 5 passed |

The walk does not discriminate: seed 974 is red on both trees. Its truncate cut the count to 0 before any tail
read it, and later acquires regrew it past the floor: no witness survives for any reader.
`test_1820_walk_seed_974_...` pins it.

### Deviation from the Required Fix

A count cut before any tail read it since the erased rows were counted still reads `balanced False` (walk seed 974):
no witness survives, so it is `UX-1820`'s, kept out of the walk by that label (0 red of 2000; released, 974 red).
An empty count planted with no row reads `None`/`_ERASED` (erased 1) where the books balance: the Out of Scope's
sandbox writing chosen bytes into the count.
