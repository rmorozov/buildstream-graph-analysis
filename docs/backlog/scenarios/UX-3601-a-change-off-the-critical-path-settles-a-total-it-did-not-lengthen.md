# UX-3601: a change beside the critical path settles a total that it did not lengthen

**Priority:** Low | **Status:** 🔴 Not Started | **Found by:** round 309's verifier, 2026-12-25 | **Serves:** R1, R3 | **Topic:** cli | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`UX-3425` lets the re-keyed elements settle a total whose direction the unchanged ones leave open, by their summed time. Seventeen elements on four
builders: the unchanged ones on the critical path ran 8% slower by noise, and the one re-keyed element, on an idle builder, went from 10.5 s to 21 s
under a wall of 46 s:

```text
Verdict: REGRESSED
  the one timed element with a new cache key took 98% longer than the unchanged ones predict (63% to 132% longer with noise), 10.4s in all
exit 4
```

The element did get slower and the build did take longer; the first did not cause the second. With the element unchanged the verdict is `no change beyond
host speed`, exit 0.

## Decomposition

surfaces: `_rekeyed_settle` in `bga/compare.py`, the critical path of each run
inputs: a changed element on the path, beside it, and beside it while it holds a builder that the path waits for
journey: R1 reads a red gate and looks for the seconds in their element
gap: summed element time stands in for wall time

## Required Fix

The re-keyed elements settle a total only by the seconds they could have added to the wall, as a replay with their baseline times would show.

## Out of Scope

The line that names their own movement, which is right as it is.

## Acceptance Test

The pair above exits 0 and still names the element; the same element on the critical path exits 4; the summed time read again reddens it.
