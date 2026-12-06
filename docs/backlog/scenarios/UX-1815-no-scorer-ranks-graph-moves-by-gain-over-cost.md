# UX-1815: no scorer ranks the graph moves (split, decouple, prune, cutoff, weak edge, recc, detached tests) by gain over cost

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1801`, `UX-1803`, `UX-1806`, `UX-1807`, `UX-1808`, `UX-1809`, `UX-1810`, `UX-1811`, `UX-1816` | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R3, R8 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Each move has an evidence row; nothing compares them. Direction 21's frame: gain(m) is the change in expected rebuild cost plus w times the change in critical path, cost(m) is maintenance plus risk (the tax of any element it adds is already a term of the rebuild cost, so it is not counted again); apply the best on paper, re-derive (blasts overlap, gains do not add), repeat until the ratio falls below a floor, then take the top moves to a two-capture A/B.

## Decomposition

Surfaces: the rows it depends on; a ranked output in `bga` beside `whatif`. Input classes: two moves whose blasts overlap; a move adding an element under a wide waist; a move with no measured duration behind it; no candidate above the floor.

## Required Fix

Rank candidate moves for a project by gain over cost, re-deriving after each pick, each with its evidence row and its assumptions, ending with the moves to A/B.

## Out of Scope

Applying any move. A unit for maintenance cost beyond a declared weight.

## Acceptance Test

On a fixture where two moves overlap fully, the second is scored after the first at near zero gain; a mutation summing gains reddens it.
