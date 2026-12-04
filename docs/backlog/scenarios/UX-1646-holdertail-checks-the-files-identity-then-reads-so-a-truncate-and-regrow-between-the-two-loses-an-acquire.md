# UX-1646: _HolderTail checks the file's identity, then reads, so a truncate and regrow between the two loses an acquire

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the round-191 breaker on bfe589739 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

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
