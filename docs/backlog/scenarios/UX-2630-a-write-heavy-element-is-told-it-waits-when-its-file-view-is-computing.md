# UX-2630: a write-heavy element is told it waits, when its `buildbox-fuse` is computing for it

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2440 | **Found by:** UX-2440's design readings, 2026-12-22 | **Serves:** R1, R4, R5 | **Topic:** analysis | **Area:** bga | **Shape:** bounded | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`bga/correlate.py`'s join verdict says "runs at only 0.47 cores busy — it is waiting, not computing" below
`_COMPUTE_BOUND_CORES`, and the builders advice prices an element at `cores_busy / builders`. Both read traced CPU
alone. On UX-2440's R1 storms the element holds 0.47-0.48 cores and its `buildbox-fuse` another 0.45 for the same
wall: the slot really draws about 0.93 cores, and the cause is its writes, not a wait.

## Decomposition

surfaces: `bga/correlate.py` (the join verdict, `_capacity` and the builders advice), its finding text
inputs: a write storm, a compute-bound element, an element that truly waits, a report with no daemon reading
gap: a low `cores_busy` has a cause the capture now measures and the advice does not read

## Required Fix

Decide in `bga/correlate.py` how the verdict and the builders advice read `fuse_cpu_us`: name file-view work as the
cause where it is large, and price a slot with it. With no daemon reading, today's text stands.

## Out of Scope

Changing `cores_busy` or `cpu_us`, which stay the element's own processes.

## Acceptance Test

In the container: a storm element's row names its file-view CPU instead of a wait; an element that sleeps still
waits; a report with no daemon reading is unchanged.
