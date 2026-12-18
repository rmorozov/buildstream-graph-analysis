# UX-1667: the 600-deep recursion guard reads a CPU bound a slow runner multiplies

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the round-192 thread on #366 and main's push run 47430560233 at 02686548 (bst-tests, ubuntu-26.04) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_width_used_reads_drivers_by_name_and_work_beside_them.py::test_a_600_deep_recursion_classifies_in_linear_time`

## Motivation

`UX-1670` moved `test_a_600_deep_recursion_classifies_in_a_tenth_of_a_second` from wall to CPU time, and it still
reds main: bst-tests on ubuntu-26.04 read 0.41 s CPU (main, run 47430560233) and 0.32 s (#366) against a 0.1 s bound,
with the answer correct; this container reads 0.0086 s. An absolute bound reads the runner, not the defect, which was
quadratic (9.84 s at depth 600, round 184).

## Decomposition

surfaces: the guard in `tests/unit/test_width_used_reads_drivers_by_name_and_work_beside_them.py`
guards: depth 600 against depth 2400, warmed, best of three
gap: a constant per-host factor fails an absolute bound
track: bounded — a ratio, as `UX-1670` did for the make scan

## Required Fix

The guard asserts the classification grows linearly with depth, not that it ends under a fixed CPU time.

## Out of Scope

The classifier itself.

## Acceptance Test

Depth 2400 costs under 8x depth 600; a quadratic pass reds it.

## Outcome (round 196, 2026-12-05) — 🟢 Done

**Premise:** held — the bound read the runner: 0.41 s on CI against 0.0086 s here, the answer 1 in both.

### The gap, measured

```text
depth  used  cpu s (this container)
150    1     0.0064
600    1     0.0086
1200   1     0.0176
2400   1     0.0353
```

Linear here; CI's 26.04 bst-tests cell reads ~40x this, so a 0.1 s bound reds there with the answer right.

### After

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_width_used_reads_drivers_by_name_and_work_beside_them.py
9 passed in 3.86s
```

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | an O(n²) pass over the rows beside each classification | `long 0.148 < 8 * short 0.0163` false, 1 of 1 |

### Deviation from the Required Fix

None.
