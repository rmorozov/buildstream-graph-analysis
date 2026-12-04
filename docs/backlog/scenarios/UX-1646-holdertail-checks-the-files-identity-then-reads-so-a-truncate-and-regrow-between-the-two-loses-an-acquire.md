# UX-1646: _HolderTail checks the file's identity, then reads, so a truncate and regrow between the two loses an acquire

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the round-191 breaker on bfe589739 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_holder_tail_reads_the_identity_it_checked.py`

## Motivation

`_HolderTail.refresh` calls `_same_file` (same inode, at least `offset` long, the last row still where it was), then
seeks to `offset` and reads. Real files and the real tail: one acquire and release read (offset 194); then, after
`_same_file` passed and before the read, the ledger truncated, pid 200's 2-token acquire appended at byte 0, and
others' rows regrowing it past 194:

```text
refresh 2: {} offset 291
refresh 3: {(400, '', ''): ('make', 1, '')}
a fresh tail over the same file: {(200, '', ''): ('make', 2, ''), (400, '', ''): ('make', 1, '')}
```

The tail never holds pid 200: a dead pid 200 would be a shortfall no final row names. The window is one refresh wide.

## Decomposition

surfaces: `tools/jobserver/audit.py` (`_HolderTail.refresh`, `_same_file`)
guards: a schedule parking the tail between `_same_file` and its read, under `UX-1644`'s harness
gap: the identity check and the read are not one observation
track: bounded

## Required Fix

The tail re-checks the file's identity after its read (size and last row against what it read), and starts over or
reads the books unknown when the two disagree.

## Out of Scope

A truncate before the tail ever read the file (`UX-1643`). A rotate, which `_same_file`'s inode check sees.

## Acceptance Test

The schedule above leaves pid 200 in the tail, or the refresh reads `None`; the walk stays green over seeds 0-999.

## Outcome

The row is worked from the coordinator's line: "`_HolderTail` checks identity then reads, racing" (task file and
lane 6's pin not on `origin/claude/project-thread-e3ruj1`). `refresh` looked at the opened fd twice: `_same_file`'s
`fstat` checked the identity, a second `fstat` recorded it (`inode`, `mtime`, the size to read). A cut between the two
was recorded as the size already read, so the next refresh saw the same size and no restart. `refresh` now takes one
`fstat` and hands it to `_same_file`; the fault walk's syscall inventory loses its
`("_HolderTail._same_file", "os.fstat")` row.

### The gap, measured

```text
$ python3 race.py   # tail read row 1 (60 B); acquire appended; truncate to 60 B after the tail's look - at 4086723cb
fstat sizes [120, 120, 60]   (open's `regular_file`, `_same_file`, the record)
next refresh: restarts 0 outstanding {}     # the cut acquire left no trace
```

### The close, measured

```text
$ python3 -m pytest -q tests/unit/test_the_holder_tail_reads_the_identity_it_checked.py   # this commit
1 passed in 0.24s
$ python3 -m pytest -n 2 -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py
93 passed in 2.89s
```

### Mutations

| mutation in `audit.py` | reddened | run |
|---|---|---|
| a second `fstat` before the record (the old two looks) | the guard: `restarts` 0, fstat sizes [120, 120, 60] | 1 failed |

Reverted from the scratch copy; 1 passed after.

**Deviation.** After UX-1643 removed the `mtime` check the guard counts the looks at the opened fd (2: `regular_file`'s
and the tail's; a second `fstat` makes 3), not a restart.
