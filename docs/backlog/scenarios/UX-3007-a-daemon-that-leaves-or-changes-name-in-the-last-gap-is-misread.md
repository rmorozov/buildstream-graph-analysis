# UX-3007: a daemon that leaves or changes its name in the last gap is misread

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 271's breaker, 2026-12-23, beside round 257's on the same file and class (`UX-2414`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/sandbox_daemons.py` · ordering

**Guard:** `tests/unit/test_a_daemons_bound_follows_who_reaped_whom.py`

**Invariant:** what was not read of the daemons' CPU is said, and a bound never claims less than was missed.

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

## Outcome (round 278, 2026-12-23) — 🟢 Done

**Premise:** held for a child that was a sandbox by name; a renamed fuse is followed since `UX-3005`.

### The gap and the close, measured

Us of `unread_us`, `/proc` told by the test:

```text
                                                               main      here
a sandbox renamed before the last read, a 0.3 s child          0         300000
a wrapper that is `bwrap` by the last read, a 0.3 s child      300000    0
casd gone after the search read 0.4 s, before the settle       0         400000
```

A listed child is followed, or left, by its name now, once a tick; and the bound is computed at every read, not only at a settle.

### Mutations verified red and reverted (4)

| mutation | reddened |
|---|---|
| followed by the first listing | `test_a_child_renamed_in_the_last_gap_has_its_own_children_followed[bwrap]` |
| a wrapper that is a sandbox by now still followed; its new name not noted | `test_a_wrapper_that_is_a_sandbox_by_now_has_no_child_followed` |
| the bound only at a settle | `test_what_the_search_read_last_is_in_the_bound` |

**Deviation:** none.
