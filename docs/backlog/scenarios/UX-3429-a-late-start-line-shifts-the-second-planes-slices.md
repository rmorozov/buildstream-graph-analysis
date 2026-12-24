# UX-3429: a START line printed late shifts every Plane 2 slice of the timeline

**Priority:** Low | **Status:** 🔴 Not Started | **Found by:** the breaker on UX-3426, 2026-12-24 | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`compute_clock_offset_us` sets the anchor element's logged START equal to its first process. `bst` prints that line up to a second
late, so with a START read 1.46 s late every Plane 2 slice is drawn 1.46 s late.

## Decomposition

surfaces: `compute_clock_offset_us` and its caller in `tools/bga_timeline.py`
inputs: an anchor whose START waited for the tick; one that did not
journey: a reader lines up processes with their element in the timeline
gap: the guards use an anchor whose two clocks agree

## Required Fix

The offset comes from the wall clock that the capture records (`bga-clocks`), where it is there.

## Out of Scope

Which element a sandbox belongs to (UX-3426).

## Acceptance Test

With the anchor's START 1.46 s late the slices keep their place; the old offset reddens it.
