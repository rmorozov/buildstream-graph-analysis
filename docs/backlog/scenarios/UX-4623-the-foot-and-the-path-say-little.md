# UX-4623: the page's foot and its critical path say little

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4482, UX-4495 | **Found by:** the fifth review of the two-plane page, 2026-12-31, chosen by the owner | **Serves:** R1, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_an_element_opens_inside_its_table.py`

## Motivation

The shut chapters fill 465 px, 806 at 390 px, with a head, a line and a button each, and three of the lines restate a total. The critical path is drawn longest first with bars from one edge, so its order is lost. A duration of 84 minutes reads `83.6 min`.

## Decomposition

surfaces: `labelFold` and the answers of `bga/viewer/chapters.js`, `renderCriticalPath` in `bga/viewer/views.js`, `duration` in `bga/viewer/primitives.js` and `bga/shown.py`, `bga/correlate.py`, `bga/viewer/style.css`
inputs: a path of one element, of thirty, with no share; a host that was not sampled; a duration at each side of an hour; paper; 390 px
track: mechanical

## Required Fix

In `bga/viewer/chapters.js` a shut chapter is one row, its question and its answer, and the row is the press. `bga/viewer/views.js` draws the path in the order it ran, each bar from where the one before it ended. `bga/shown.py` and the page say hours from an hour up.

## Out of Scope

The figures behind an answer.

## Acceptance Test

`tests/unit/test_an_element_opens_inside_its_table.py`: a shut chapter is one short row that opens on a press, each bar of the path starts at the sum of the shares before it, and the page and the findings say one duration alike. Mutation: every bar from the left edge.

## Outcome (round 371, 2026-12-31) — 🟢 Done

The builds, the export and the command are those of `UX-4620`, `foot` at 1,200 and 390 px on
`fdsdk@798668ba` (macro: 465 and 760 before, 386 and 646 after):

```text
a time of 83.6 min               before "83.6 min", now "1 h 24 min"
the foot, six shut chapters      before 465 px and 806 at 390 px, now 452 and 762
```

The acceptance test is `python3 -m pytest -q tests/unit/test_an_element_opens_inside_its_table.py`: 19 passed in 6.69 s.

The path is drawn in the order it ran on one scale, each bar from where the one before it ended; the elements between the longest are one line that
says how many and how long. A shut chapter says what this run answers, and a press anywhere on its row opens it.

| mutation | reddened |
|---|---|
| every bar from the left edge | `test_an_element_opens_inside_its_table.py`, the path |
| hours from 90 minutes up, on the page | the same, an hour |
| hours from 90 minutes up, in the findings | the same |
| the row of a shut chapter is no press | the same, a shut chapter |
| a block that settles under the anchor counts as the reader | `test_forward_returns_to_the_offset_it_left.py`, 459 and 580 px off |
| the browser's own shift in a landing's first frame counts as the reader | `test_the_narrow_rail_jump_box_keeps_the_place_read.py`, 3 of 16 runs |

CI found that last one: rows are far shorter than the 600 px a section is estimated at, so on `macro_micro` at 1,440 px Forward left
`#overview` 459 px and `#capacity_recommendation` 580 px from where it was left (205 and 1 px before this round); both hold it now.

It found one more: on the 1,202-element page at 390 px, Forward put a card it had landed on 795 px off, out of view, in 3 of 16 runs of the jump
case, 0 of 6 on `4efc7360c`. The landing's first frame draws blocks, the browser shifts the view for them, and the landing took that for the
reader's own scroll. It now reads its place after that frame: 0 of 26 runs.

**Deviation from the Required Fix:** none.
