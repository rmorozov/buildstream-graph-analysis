# UX-1801: the rebuild-cost ranking multiplies reach by duration but not by how often the change lands

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1800` | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R3, R8 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`exposure` ranks own duration × upstream building elements; R3 and R8 ask which waist costs the most hours a month. That is the expected rebuild cost R = Σ over landings of Σ over x in rekey(L) of d(x): reach × rate × duration, with blasts as a union per landing because overlapping blasts do not add. The fdsdk replay attributes each commit to its widest-touched element and classes it (build tools 39.0% of re-keyed builds, libraries 52.4%, toolchain 4.8%, interface 3.8%), but in builds, not hours: durations exist for 126 of 1,102 elements.

## Decomposition

Surfaces: `bga/exposure.py` or a sibling; `UX-1800`'s per-commit sets; durations from a snapshot. Input classes: an element with no measured duration; two commits whose blasts overlap; a commit touching elements of two classes; a window with no durations at all.

## Required Fix

Rank the elements whose changes cost the most measured build seconds per window: per landing the union of re-keyed elements weighted by their durations, attributed to the widest-touched element, grouped by a cause class the project declares, defaulting to the prototype's name regex (build tool, library, toolchain, interface). Elements without a duration are counted and named as unpriced, never priced at zero.

## Out of Scope

Batching of landings by a merge queue. Choosing the class regex for every project.

## Acceptance Test

On fdsdk's replay with the cold capture's durations, the output names the share of re-keyed builds it could price, and the class shares in builds read build tools 39.0%, libraries 52.4%, toolchain 4.8%, interface 3.8% of 451,818. A two-landing fixture whose blasts overlap prices the overlap once; a mutation that sums per-element blasts reddens it.
