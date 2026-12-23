# UX-2847: the timeline drops most dependency arrows of a build that fetches

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R1 | **Topic:** analysis | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`bga timeline` on run N: 300 generated C++ elements, 4 builders x 4 jobs on 4 cores, cold: 839 of 1,140 dependency
arrows are dropped because "the two slices do not begin in the dependency's order". Five edges have build spans that
really overlap out of order. The arrow's end is the element's first slice, and on a cold build that is its fetch,
which starts before the dependency builds.

## Decomposition

surfaces: the flow writer in `tools/bga_timeline.py`
inputs: a cold build with fetches, a cached one, an element with only a fetch, a retried build
journey: the Perfetto handoff
gap: the picture whose use is the chain has a quarter of its links, and only on cold builds

## Required Fix

The arrow ends at the consumer's build slice, and at its first slice when it has no build.

## Out of Scope

Arrows between fetches.

## Acceptance Test

On a build whose fetches start first every in-order build edge has its arrow; taking the first slice again reddens it.
