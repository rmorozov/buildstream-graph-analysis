# UX-4485: the rail is a stack of boxes with its tools above its map

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the design review of the two-plane page, 2026-12-30, chosen by the owner | **Serves:** R1, R3, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_finding_is_a_row.py`

## Motivation

Seven boxed buttons, one a chapter, with a count at the end of each title, stand under Prev, Next and a line on their keys. The section links are all
in the link's blue, so the one that says where the reader is differs by weight alone.

## Decomposition

surfaces: `toc` and `stepper` in `bga/viewer/nav.js`, `labelFold` in `bga/viewer/chapters.js`, `bga/viewer/app.js`, `bga/viewer/style.css`, styleguide §3h
inputs: a run with a timeline, one in a store, one with neither; 1440 and 390 px
track: mechanical

## Required Fix

In `bga/viewer/nav.js` the jump box is first, then the map, then its tools. A chapter row has no box and its count is at the right edge. Section links are muted, and the current one is in ink.

## Out of Scope

What the rail lists, and the keys.

## Acceptance Test

`tests/unit/test_a_finding_is_a_row.py`: the rail's order and one right edge for every count. Mutation: the tools before the map.

## Outcome (round 361, 2026-12-30) — 🟢 Done

The order in the document is the order seen, so Tab follows it. The timeline's button and the run picker stay above the map: they were put in view on purpose (`UX-397`).

| mutation | reddened |
|---|---|
| the tools before the map | `test_the_rail_leads_with_the_jump_box_and_its_tools_follow_the_map` |
| counts in the line | `test_the_counts_stand_in_one_column` |

**Deviation from the Required Fix:** none.
