# UX-1528: a failed ledger read is treated as current, so a holder is refunded twice or not at all

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1510` | **Found by:** the round-182 UX-1510 review-fix harness | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py`, `tests/unit/test_a_ledger_the_sandbox_replaced_blocks_no_reader.py`, `tests/unit/test_a_file_the_sandbox_replaced_in_the_bind_freezes_no_reader.py`

## Motivation

`_HolderTail.refresh` answers EIO with the tail it last read. `_gone_holders`' re-read after the liveness test then
refunds a holder that already released: 3 refunded, 0 lost. `_close_holders_of` leaves holders the exit refund already
paid, so the audit pays them again: 4 refunded, 2 lost.

## Decomposition

surfaces: `_HolderTail.refresh`, `_gone_holders`, `_close_holders_of` in the jobserver package
guards: a read that fails is reported as unknown, never as the last tail; no holder is refunded twice or left unpaid
gap: no test injects EIO into the ledger re-read
track: judgement; the architect names the invariant

## Required Fix

A failed refresh returns unknown and the caller refunds nothing on it; each holder is paid once across the exit refund
and the audit.

## Out of Scope

The tail's torn-row read (`UX-1531`).

## Acceptance Test

Each reproduction (EIO on the re-read, EIO in `_close_holders_of`) pays every holder exactly once. Mutation: restore
the last-tail answer on EIO (red).

## Decision

Architect, 2026-12-02. Every `refresh()` caller trusts the stale tail: `_gone_holders` twice, `_close_holders_of`, and
both `_write_final`s (`pool.py:1040`, `:1517`).

```text
Route:     _HolderTail.refresh returns None on OSError (state kept for the next read); _gone_holders returns [] on either
           None; _close_holders_of on None records the element in Broker._unclosed; _audit_wrapper_leaks first closes each
           _unclosed element's holders from a good read and audits nothing on a failed one; both _write_final rows on None
           write balanced None, unknown _UNCOUNTED; _outstanding_wrapper_holders returns {} on None
Rejected:  retry the read in place (EIO persists within a tick); refund from the stale tail and settle later (pays twice:
           the reproduction); an exception from refresh (every caller in a worker loop becomes an error row)
Files:     tools/jobserver/pool.py (_HolderTail.refresh, _outstanding_wrapper_holders, _gone_holders, PoolController._write_final,
           Broker._close_holders_of, _audit_wrapper_leaks, _write_final); tests/jobserver_harness.py (unfaulted emptied);
           tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py (_SITES refresh open -> PAUSED; two pins flipped)
Guard:     the two pins flip to plain tests: test_a_failed_re_read_after_the_liveness_test_refunds_nothing (the next
           clean audit refunds 0 for ('c', 0)) and test_a_failed_read_at_a_sandbox_exit_closes_its_holders_on_the_next_read
           (refunded 2 for ('E', 'a.bst'), which lost 2); the walk now faults EIO at refresh's open over 20 seeds
Mutation:  refresh answers the last tail on EIO; drop the _unclosed retry; audit before the retry - each red
Class:     product (R4)
Invariant: per holder, refunds == losses at the end and <= at every step, across exit refund and audit; the walk with
           Harness.unfaulted == {} (EIO at refresh, interleaved with release rows, exits and audits)
```

Estimate ~40 production + ~40 test lines; opus. No protocol change.

## Outcome

### The gap, measured

```text
$ python3 -m pytest -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py  # the new tests on d9dfad9a8's pool.py
test_a_failed_re_read_after_the_liveness_test_refunds_nothing    audit_leaks refunded 3 for ('c', 0), which lost 0
test_a_failed_read_at_a_sandbox_exit_closes_...                  AttributeError: 'Broker' object has no attribute '_unclosed'
test_a_failed_ledger_read_at_stop_..._row[controller]           a controller final row names 0 of a 2 shortfall
test_a_failed_ledger_read_at_stop_..._row[broker]               a broker final row names 0 of a 2 shortfall
4 failed, 29 passed     # the walk's 20 seeds stay green there: none of 0-19 meets the defect
$ seeds.py 0 300  # walk(seed, steps=300), EIO now injected at refresh's open, d9dfad9a8's pool.py
397 EIO injected; 5 of 300 red (62 143 156 165 211): "_audit_wrapper_leaks refunded 6 for ('E', 'n.bst'), which lost 3"
```

### The close, measured

```text
$ python3 -m pytest -q -n 2 tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py \
    tests/unit/test_each_review_reproduction_replays_under_the_harness.py
51 passed in 3.40s
$ seeds.py 0 300  # the same walk, this pool.py
{'refresh EIO injected': 413, 'green': 300}    # 0 red, 0 that judged no final row
```

`Harness.unfaulted` is empty and `_SITES` names `_HolderTail.refresh` `open` PAUSED. With the fault injected, seed 8's
two final rows were both refused (ENOSPC) and the walk judged no final row; the harness now judges a final row's verdict
at its append whether or not it lands, and only a landed one is the row nothing may move after.

### Mutations verified red and reverted (7)

Against `test_the_pool_never_holds_more_than_its_ceiling.py` (33 tests), `-n 2`, `pool.py` restored from a copy.

| # | mutation | red |
|---|---|---|
| M1 | `refresh` answers the last tail on `OSError` | 4: both stop-row cases, the re-read, the sandbox exit |
| M2 | `_audit_wrapper_leaks` drops the `_unclosed` retry | 1: the sandbox exit (`refunded 4 ... lost 2`) |
| M3 | the retry runs after `_gone_holders` (audit first) | 2 in this form: the sandbox exit, the walk's site coverage; 1 in the verifier's (retry call emptied, the sandbox exit) |
| M4 | `_gone_holders` ignores a failed re-read | 1: the re-read (`refunded 3 for ('c', 0)`) |
| M5 | `PoolController._write_final` falls back to the stale tail | 1: the stop row `[controller]` |
| M6 | `Broker._write_final` falls back to the stale tail | 1: the stop row `[broker]` |
| M7 | `refresh` drops its missing-ledger branch (never read: empty) | 1 of the 1935 jobserver tests: `test_a_broker_with_no_controller_row_names_why_it_reads_null` |

### Review fixes (the attacking verifier's two holds)

```text
H1 reproduced: broker-owned run, EIO on the controller's stop-time refresh, the broker's own read clean
  [('controller', None, 'the ledger could not be read at stop: its holders are uncounted', pool None, vault None),
   ('broker',     None, 'the ledger could not be read at stop: its holders are uncounted', pool None, vault None)]
H2 reproduced: flip.py, a ledger that existed, first read EIO, then deleted: refresh() == {} (read as never written)
```

- H1: under `broker_owns_audit` a failed read at the controller's stop keeps `pool` and `vault` and nulls only `holders`,
  `debt`, `outstanding` (informational there); the broker's own read decides, `_UNTAILED` only when its own read fails.
- H2: `_HolderTail.seen` is set at any open, read or not; a missing file answers None once seen, `{}` only if never.
- Deviation from the Decision's "no protocol change": `_UNTAILED` is a new `unknown` reason and
  `docs/design/jobserver-protocol.md` gained a row (and its `broker owns the audit` row a clause).
- Not fixed, owned by `UX-1530`: a re-run of the same element before the next good read closes the new run's holder
  too (`_unclosed` is keyed by element): paid late, never lost or doubled.

Red: R1 `_write_final` withholds on a failed read again 1 (`..._leaves_the_broker_its_verdict`); R2 the missing-ledger
branch tests `inode`, not `seen` 1 (`[first read failed, deleted]`); R3 a missing ledger always `{}` 2; R4 always None
1 (`[never existed]`); R5 a failed open leaves `seen` unset 1; R6 None for a good read of an empty file 1.

```text
$ python3 -m pytest -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py \
    tests/unit/test_each_review_reproduction_replays_under_the_harness.py
56 passed in 2.87s
$ hunt.py 0 300   # the walk, this pool.py
refresh EIO injected 417 ... None red 0 of 300 []
```

**Review fixes** (breakers at 9a8561130 `fifo.py`; b0c61fb67 `fifo_dec.py`, `fifo_ctl.py`, `mint.py`): a FIFO ledger hung
`stop`, a FIFO decisions file froze the controller (0 ticks, stop 3.25 s), and the helper wrote its row into the vault
the ledger linked to (268 of 4). Every open of a bind file (ledger, shim files, the memory gate, `follow_sandbox_roots`,
`read_invocations`, the raw log, the probe cache, copy-out) takes `regular_file` (`O_NONBLOCK|O_NOFOLLOW`, EINVAL unless
`S_ISREG`), a refresh reads at most `_TAIL_MAX`; `token.c` opens O_NONBLOCK and refuses all but a regular file. The
second guard holds every open in the pool package and the shim, and every call handed a bind path. After: 0.003 s; 10
rows, stop 0.00 s; vault 4. Failed: NONBLOCK 5, S_ISREG 1, NOFOLLOW 4, cap 1, shim 2; `_sandboxes` 4, roots 3, trace log
3, raw log 2, invocations 2, shim count 2, `copyfile`, copytree, `move_out`, stream 1 each; C S_ISREG 1, O_NONBLOCK 1.
