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

The row was worked from the coordinator's line ("`_HolderTail` checks identity then reads, racing"); its first close
(one `fstat` per refresh) did not close it. Codex's review of PR #372 at e63b58d3b gave the schedule that still
loses holders: the tail reads an acquire/release pair, pid 400's acquire is appended, and the contents are replaced
in place by acquires for pids 200, 300 and 400 just after `_same_file` succeeds. The check had passed on the old
bytes; the read then took the new file's bytes past the old offset as if they followed the old ones.

`refresh` now keeps the check it made (`last_end`, `last_line`) and the state before the read; after the read it
`pread`s those bytes again. Changed, the file was replaced between the check and the read: the pre-read state is
restored, the tail restarts (`restarted`, `forgotten` as for any cut) and reads the file from 0 in the same
refresh. A replace after the post-read check is caught by the next refresh's check. The `mtime` check is gone
(UX-1643), so the guard is the scheduled race, not a count of `fstat` calls.

### The gap, measured

```text
$ python3 -m pytest -q tests/unit/test_the_holder_tail_reads_the_identity_it_checked.py   # audit.py at e63b58d3b
E   AssertionError: [[400, "", ""]]          # outstanding after the refresh: pids 200 and 300 lost, restarts 0
1 failed
```

### The close, measured

```text
$ python3 -m pytest -q tests/unit/test_the_holder_tail_reads_the_identity_it_checked.py   # this commit
1 passed in 0.32s    # this refresh and the next: {200, 300, 400}, restarts 1, forgotten {}; a fresh reader agrees
```

### Mutations

| mutation in `audit.py` | reddened | run |
|---|---|---|
| the post-read check dropped (`if False and check[1] ...`) | the guard: `[[400, "", ""]]` | 1 failed |
| no `_restore(before)` before the restart | the guard: `forgotten` names pid 400, read past the check | 1 failed |

Each reverted from the scratch copy; 1 passed after.
