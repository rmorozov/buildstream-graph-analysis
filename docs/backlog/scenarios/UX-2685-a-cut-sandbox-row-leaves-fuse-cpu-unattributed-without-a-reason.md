# UX-2685: a cut sandbox row leaves its fuse CPU unattributed, and no reason is given

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 251's breaker on the head joined with `UX-2440`, beside round 255's on the same file and class (`UX-2414`), 2026-12-23 | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/sandbox_daemons.py` · failed-write

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Two sandboxes, the first invocation row cut: `sandboxes: 1`, `fuse_views: 2`, 390,000 of 790,000 us unattributed and
`reason: null`, which the schema reads as nothing left unjoined. `unreadable.invocation_rows` is 1 elsewhere.

Round 255's line under the same path and class (a refused row written twice, one kept) changes no figure.

## Decomposition

surfaces: `_missing`, `summary` in `tools/sandbox_daemons.py`
inputs: one row of two cut, every row cut, none cut
gap: a view no invocation row names is counted and not said

## Required Fix

`reason` says how many fuse views no sandbox record names.

## Out of Scope

Guessing the element of an unnamed view.

## Acceptance Test

The capture above gives a `reason` naming one unjoined view; a whole one still gives null. A mutation that drops the
count reddens it.

## Outcome (round 271, 2026-12-23) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

```text
two fuses, one invocation row cut   main  reason None    here  "1 of 2 fuse views named by no sandbox record"
both rows there                     main  reason None    here  reason None
a view two elements share           main  reason None    here  "1 of 2 fuse views bound to no single element"
```

A fuse whose argv went unread counts as an unnamed view.

### Mutations verified red and reverted (3)

| mutation | reddened |
|---|---|
| the unnamed count dropped | `test_a_view_no_sandbox_record_names_is_counted_in_the_reason` |
| the shared count dropped | the same |
| two unread views counted as one | the same |

**Deviation:** `test_each_daemon_is_read_once_and_no_one_elses` asserted a null reason with two unnamed views; it now
asserts the count.
