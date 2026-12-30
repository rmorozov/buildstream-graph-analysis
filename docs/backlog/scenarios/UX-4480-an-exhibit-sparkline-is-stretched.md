# UX-4480: a curve that fills its column has oval dots and an uneven line

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the design review of the two-plane page, 2026-12-30, chosen by the owner | **Serves:** R1, R3, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_build_is_drawn_over_time.py`

## Motivation

The builder sweep and every other exhibit sparkline scale a 100 x 60 box to the column's width and 9rem. On a build of
131 elements at 1440 px the drawing is 681 x 144 px: 6.8 across and 2.4 down. A circle is an oval nearly three times as wide
as high, and the line is thicker where it falls. Its axis was wider than the curve too: 836 px under 681.

## Decomposition

surfaces: `sparkline` in `bga/viewer/drawings.js`, `bga/viewer/style.css`
inputs: an exhibit, an annotation, a marked point
track: mechanical

## Required Fix

In `bga/viewer/drawings.js` an exhibit's line and dots are strokes in screen pixels, whatever the box does. The axis and the curve end at one place.

## Out of Scope

The store trend and the compare band, which draw no circle on this path. An annotation is as it was.

## Acceptance Test

`tests/unit/test_the_build_is_drawn_over_time.py`: on a box stretched more than twice, each dot is a round cap of no length. Mutation: a circle again.

## Outcome (round 361, 2026-12-30) — 🟢 Done

A dot is a path of no length with a round cap and `vector-effect: non-scaling-stroke`. The column's bound moved from the drawing to the exhibit, so the axis ends with the curve.

| mutation | reddened |
|---|---|
| a dot is a circle again | `test_a_dot_on_a_stretched_exhibit_is_round` |
| no round cap | `test_a_dot_on_a_stretched_exhibit_is_round` |

**Deviation from the Required Fix:** none. The point this run was at is a filled dot in ink now, where it was hollow: a stroke has no inside.
