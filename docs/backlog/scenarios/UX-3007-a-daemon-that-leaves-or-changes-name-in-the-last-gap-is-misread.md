# UX-3007: a daemon that leaves or changes its name in the last gap is misread

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 271's breaker, 2026-12-23, beside round 257's on the same file and class (`UX-2414`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/sandbox_daemons.py` · ordering

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A `buildbox-fuse` renamed between the last tick and `close()`, with a child that burned 0.3 s: `unread_us` 0 and no fuse row,
since `Daemons._list_children` follows only a child it had not listed before. Renamed a read earlier, the child reads 290000.

Round 257's line: a fuse and its wrapped casd gone within one tick leave the bound too large; it errs up.

## Decomposition

surfaces: `Daemons._list_children` in `tools/sandbox_daemons.py`
inputs: a fuse and a sandbox that exec another name, in the last gap and before; a listed child already followed, once
gap: CPU neither read nor said

## Required Fix

A listed child is followed by its name now, whatever it was called before.

## Out of Scope

`UX-3005`'s wrapper that keeps the name.

## Acceptance Test

With the rename above the 0.3 s are in `unread_us`. A mutation back to the first listing reddens it.
