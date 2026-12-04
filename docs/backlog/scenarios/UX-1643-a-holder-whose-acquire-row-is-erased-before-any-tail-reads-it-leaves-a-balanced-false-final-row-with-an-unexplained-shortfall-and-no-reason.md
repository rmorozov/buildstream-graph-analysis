# UX-1643: a holder whose acquire row is erased before any tail reads it leaves a balanced:False final row with an unexplained shortfall and no reason

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1640` | **Found by:** the round-191 breaker on bfe589739 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_acquire_erased_before_any_read_leaves_the_books_unknown.py`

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

## Outcome

**PARTIAL close. The row stays open: the truncate cases are not closed.**

Closed (rotate): the controller's tail reads the ledger it creates, so a rotate before the first read is another
inode, a cut; the broker's final row reads unknown when the controller's row it extends carries `restarted`.
Open (truncate): a truncate that leaves the file at the size the tail already read (0 at construction) erases an
unread acquire with no trace in size, inode or the bytes before the offset; the final row reads `balanced: false`
with a shortfall nothing names. The `mtime` check in `_HolderTail._same_file` was removed (UX-1642 review 4): it
restarted the tail on a healthy append-only ledger (`mtime` moves before size) and, on an ENOSPC-refused append,
re-refunded a dead holder. A header row was refused: it failed 17 standing guards. Untried: a write counter the
writers keep beside the ledger.

### The gap, measured

```text
$ python3 p1643.py   # dead wrapper took 2, its acquire appended, truncated or rotated, no read before; stop - at 1a2173837
controller truncate {'vault': 2, 'pool': 4, 'outstanding': 0, 'balanced': False, 'unknown': None, 'restarted': None}
controller rotate {'vault': 2, 'pool': 4, 'outstanding': 0, 'balanced': False, 'unknown': None, 'restarted': None}
broker truncate {'vault': 2, 'pool': 4, 'outstanding': 0, 'balanced': False, 'unknown': None, 'restarted': None}
broker rotate {'vault': 2, 'pool': 4, 'outstanding': 0, 'balanced': False, 'unknown': None, 'restarted': None}
```

### The close, measured (rotate only)

```text
$ python3 p1643.py   # this commit, mtime check removed
controller truncate {'vault': 2, 'pool': 4, 'outstanding': 0, 'balanced': False, 'unknown': None, 'restarted': None}
controller rotate {'vault': 2, 'pool': 4, 'outstanding': 0, 'balanced': None, 'unknown': '...: its holders are uncounted', 'restarted': 1}
broker truncate {'vault': 2, 'pool': 4, 'outstanding': 0, 'balanced': False, 'unknown': None, 'restarted': None}
broker rotate {'vault': 2, 'pool': 4, 'outstanding': 0, 'balanced': None, 'unknown': '...: its holders are uncounted', 'restarted': 1}
$ python3 p1642.py   # the verifier's seed-259 order: tail reads the empty ledger, acquire lands, truncate to 0
{'pool': 4, 'vault': 2, 'debt': 0, 'outstanding': 0, 'balanced': False, 'unknown': None, 'restarted': None}
$ python3 -m pytest -q tests/unit/test_an_acquire_erased_before_any_read_leaves_the_books_unknown.py
4 passed in 0.30s     # with the truncate cases, before the mtime check was removed
```

`mtime` resolution on this host's ext4: 20000 appends gave 20000 distinct `st_mtime_ns`.

### Mutations

| mutation | reddened | run |
|---|---|---|
| `controller.py`: drop the tail's read at construction | controller rotate, broker rotate | rotate cases fail |
| `broker.py`: `cut = forgotten` (the controller's `restarted` ignored) | broker rotate | 1 failed |
| `if self.outstanding` gate returns (`test_a_restart_with_no_holder_open_still_makes_the_books_unknown`, rotate) | that guard | 1 failed, 6 passed |
| a second `fstat` in `refresh` (UX-1646 guard now counts 2 looks at the opened fd) | the UX-1646 guard | 1 failed |

The `[*-truncate]` cases relied on `mtime` and are dropped. A broker tail read at construction was tried and dropped:
no case reddened without it.

**Deviation.** Truncate cases stay open (`balanced: False`, `restarted: None`); only rotate is closed. The first
commit's "4 failed" and "4 passed" for all four cases no longer hold.
