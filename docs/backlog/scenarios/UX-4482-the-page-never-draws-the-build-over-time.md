# UX-4482: no drawing shows what ran when, or whether the machine was full then

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4481 | **Found by:** the design review of the two-plane page, 2026-12-30, chosen by the owner | **Serves:** R1, R3, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_build_is_drawn_over_time.py`

## Motivation

The page draws distributions, series over an order, totals split into parts and values on one axis (styleguide §2d). None
puts two series and a set of spans on one time axis, which is the picture a reader makes in their head from three sections.

## Decomposition

surfaces: `lanes` in `bga/viewer/drawings.js`, `renderOverTime` in `bga/viewer/decision.js`, `bga/viewer/style.css`, styleguide §2d
inputs: a path of 25 builds, one of six far apart, none; a host series and none; 1440 and 390 px; dark, light and paper
track: mechanical

## Required Fix

`bga/viewer/drawings.js` gains lanes, a fifth instrument: a label and a mean beside each, one axis under all, its values in a table. The decision
draws the critical path, the elements building and the cores busy.

## Out of Scope

Every element's own bar: the timeline in Perfetto is that. Zoom and selection.

## Acceptance Test

`tests/unit/test_the_build_is_drawn_over_time.py`: in a browser at both widths each mark stands at its published share of the lane, and the three lanes share both edges. Mutation: a mark's width read off its place.

## Outcome (round 361, 2026-12-30) — 🟢 Done

A picture of 1,024 x 238 px at 1440. A mark too narrow for its name says it on hover and in the table. The table has one row a build: when it
started, how long it took, and both series' value then. A run with no host series draws two lanes.
A screen reader hears one named image; each lane was a second one with no name, until the tree was read. On 4,002 elements and 16 builders the
picture holds: 40 builds of the path on 1,024 px, and the landed page is 2,861 px.

| mutation | reddened |
|---|---|
| a mark's width read off its place | `test_a_mark_stands_where_its_build_ran` |
| a lane read out on its own | `test_every_lane_is_on_one_axis_and_names_what_it_holds` |
| one lane short of the axis | `test_every_lane_is_on_one_axis_and_names_what_it_holds` |

**Deviation from the Required Fix:** none.
