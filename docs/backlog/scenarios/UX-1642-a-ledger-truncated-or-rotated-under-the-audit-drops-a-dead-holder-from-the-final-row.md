# UX-1642: a ledger truncated or rotated under the audit drops a dead holder from the final row

**Priority:** High | **Status:** 🟢 Done | **Depends on:** `UX-1640` | **Found by:** the round-191 `UX-1640` harness (a truncate or rotate at the audit's refresh open) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_replaced_ledger_names_the_holders_the_audit_forgot.py`, `tests/unit/test_no_refund_follows_a_ledger_restart.py`

## Motivation

A host wrapper takes 2 tokens and acquires; the audit's tail reads the acquire; the wrapper is killed. The next
`_HolderTail.refresh` open meets a truncate or rotate and starts over with `outstanding = {}`, so the final row reads
`balanced: False` with debt 0 and outstanding 0:

```text
a controller final row names 0 of a 2 shortfall      (truncate and rotate both)
```

The tail knew it had started over, so it could have withheld the verdict. The trace directory is a read-write bind,
so a sandbox can replace the ledger. Walk: 37 of seeds 0-999 red with the keep-out released (`python3 -m tests.jobserver_harness 0 1000 --release UX-1642`, at 9069a0b7b); an acquire erased before any tail read it is `UX-1643`'s, not this row's.

## Decomposition

surfaces: `tools/jobserver/audit.py` (`_HolderTail.refresh`), the controller's and broker's final rows
guards: both `test_1642_*` pins, flipped; the walk with its keep-out released
gap: keep the read holders across a restart, or read the books unknown and name it
track: bounded

## Required Fix

A tail that starts over keeps the holders it already read, or marks the books unknown and names the restart.

## Out of Scope

The decisions file's truncate (`UX-1545`).

## Acceptance Test

Both `test_1642_*` cases flip from pins to guards, and the walk with the keep-out released is green over seeds 0-999.

## Outcome

End state: a tail that starts over on a replaced ledger still resets, but `_HolderTail._forget` records the holders
open then (`restarted`, `forgotten`). Every start over counts in `restarted`, even with no holder open, and makes the
books unknown (`balanced: null`, `unknown` names the restart). `forgotten` is keyed by holder: one forgotten on
several restarts is named once. A forgotten holder is never refilled (`test_a_relays_rows_rewritten_in_place_are_read_again`).
After a restart `_gone_holders` returns nothing, so neither audit (`PoolController.audit_leaks`,
`Broker._audit_wrapper_leaks`) refunds for the rest of the run. No `mtime` check in `_same_file` (UX-1643).
The verdict's writer is `controller.py` with no broker, else `broker.py`; the protocol page names both fields.

### The gap, measured

```text
$ python3 gap1642b.py   # dead host wrapper took 2, tail read its acquire, ledger truncated/rotated, controller.stop() - at a535a2fca
truncate {'vault': 2, 'pool': 4, 'debt': 0, 'outstanding': 0, 'balanced': False, 'unknown': None, 'restarted': None, 'forgotten': None}
rotate {'vault': 2, 'pool': 4, 'debt': 0, 'outstanding': 0, 'balanced': False, 'unknown': None, 'restarted': None, 'forgotten': None}
$ python3 p1642b.py   # a restart per cut, no holder open on the later ones - at bc6f86bcf
restarts 3 forgotten tokens 6 rows 3 outstanding {(42, '', ''): ('cc', 2, '')}
$ python3 truncate_cut_release.py w3   # breaker: truncate cutting a release the tail had read - at 7f4e6d6f5
audit 1 rows: 0 vault: 7 (pool 7)
audit 2 rows: 1 vault: 9 (pool 7)
final balanced: None unknown: the ledger was truncated or replaced ...: its holders are uncounted forgotten: [] surplus: 2
```

### The close, measured

```text
$ python3 gap1642b.py   # first commit
truncate {'vault': 2, 'pool': 4, 'debt': 0, 'outstanding': 0, 'balanced': None, 'unknown': 'the ledger was truncated or replaced under the audit: the holders it had read are uncounted', 'restarted': 1, 'forgotten': [{'pid': 1375, 'tool': 'cc', 'tokens': 2, 'element': ''}]}
rotate {... the same, 'forgotten': [{'pid': 1376, 'tool': 'cc', 'tokens': 2, 'element': ''}]}
$ python3 p1642b2.py   # p1642b read through `_forgotten_fields` (`forgotten` is a dict now)
restarts 3 forgotten tokens 2 names 1
$ python3 truncate_cut_release.py w3   # this commit
audit 1 rows: 0 vault: 7 (pool 7)
audit 2 rows: 0 vault: 7 (pool 7)
final balanced: None unknown: ... forgotten: [] surplus: 0
$ python3 -m pytest -q tests/unit/test_a_replaced_ledger_names_the_holders_the_audit_forgot.py
5 passed in 0.24s     # first commit
$ python3 -m pytest -n 2 -q $(python3 tools/dev_touching.py --base a535a2fca --list)   # 84 files
3519 passed, 4 skipped, 4 warnings in 450.44s   # first commit
```

The four UX-1459 guards in `test_the_leak_audit_reads_each_row_once.py` that asserted a refund after a truncate or
rotate now assert the tail read the new head (`_held`) and the audit refunded nothing; they redden when the restart
is dropped (5 failed).

### Mutations

| mutation in `audit.py` unless named | reddened | run |
|---|---|---|
| drop the `self._forget()` call (no restart record) | controller and broker, truncate and rotate | 4 failed, 1 passed |
| `_forgotten_fields` always `{}` | controller and broker, truncate and rotate | 4 failed, 1 passed |
| `controller.py`: `balanced` ignores `forgotten` | controller, truncate and rotate | 2 failed, 3 passed |
| `broker.py`: `balanced` ignores `forgotten` | broker, truncate and rotate | 2 failed, 3 passed |
| `restarts += bool(self.outstanding)` (the `if self.outstanding` gate) | the restart with no holder open | 1 failed, 6 passed |
| `forgotten` keyed per restart | named once | 1 failed, 6 passed |
| drop the `holders.restarts` gate in `_gone_holders` | controller, broker | 2 failed |
| `_same_file` never restarts | the four rewritten UX-1459 guards and the relay rewrite | 5 failed, 13 passed |

Each reverted from the scratch copy; guards green after.

**Deviation.** A truncate to the size the tail already read stays unseen without the removed `mtime` check
(restarted healthy appends, re-refunded a dead holder on ENOSPC); open under UX-1643.
