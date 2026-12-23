# UX-3120: a child of a sandbox daemon that could not be listed leaves the bound at zero

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 278's breaker, 2026-12-23, pre-existing | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_daemons_bound_follows_who_reaped_whom.py`

**Invariant:** what was not read of the daemons' CPU is said, and a bound never claims less than was missed.

## Motivation

`Daemons._list_children` in `tools/sandbox_daemons.py` counts a fault when casd's children, or a new child's stat, cannot be read, and
leaves `unread_us` as it was. A child that burned 0.5 s, its read failing on every tick, alive at the close:

```text
unread_us 0, read_faults 21, "21 reads of /proc failed, so a daemon may be missing"
```

One failure at the last read is enough: 582 of 6,000 random runs with 3% of reads failing.

## Decomposition

surfaces: `Daemons._children`, `Daemons._list_children`, `Daemons._settle` in `tools/sandbox_daemons.py`
inputs: the listing and the child's stat; every tick, the last one, one that recovers
gap: the bound says 0 where it is not known

## Required Fix

A parent whose children were not all read has no bound until a tick reads them all.

## Out of Scope

A search of the tree that failed before a casd was seen; the reason counts the failed reads.

## Acceptance Test

With each failure above `unread_us` is null, and a whole tick after it gives the bound back. A mutation that keeps the bound reddens it.

## Outcome (round 278, 2026-12-23) — 🟢 Done

**Premise:** held.

### The gap and the close, measured

`unread_us` with a 0.5 s child whose listing, or whose own read, fails on every tick: 0 on main, null here; the next whole tick gives
500000 back. Of 600 random runs with 1% of reads failing, none claims less than was missed without saying null.

### Mutations verified red and reverted (4)

| mutation | reddened |
|---|---|
| the bound kept until the settle | `test_a_casd_that_left_after_its_listing_failed_has_no_bound` |
| the child's own failed read not counted | `test_a_child_that_could_not_be_listed_leaves_no_bound` |
| the settle gives a bound to a parent not fully listed | the same |
| unknown for good | the same |

**Deviation:** none.
