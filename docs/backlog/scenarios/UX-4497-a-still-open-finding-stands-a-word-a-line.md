# UX-4497: a still-open finding stands a word a line

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4484 | **Found by:** the fourth review of the two-plane page, on a build with earlier runs, 2026-12-30 | **Serves:** R1, R3, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_chapter_is_questions_and_answers.py`

## Motivation

A finding's title carries its severity and, on a run with earlier ones, "Still open" and for how many runs. The second badge came before the title, and the row's grid gave the title the badge's own column: 5rem, a word a line. On a page of 4,002 elements with two runs the findings alone were 1,000 px longer.

## Decomposition

surfaces: `.finding-row` in `bga/viewer/style.css`
inputs: a finding with one badge, with two; no earlier run; 390 px
track: mechanical

## Required Fix

In `bga/viewer/style.css` the badge after the severity stands after the title, in the title's column.

## Out of Scope

What a finding's state is, and the severity's place.

## Acceptance Test

`tests/unit/test_a_chapter_is_questions_and_answers.py`: on a page whose findings are still open, each title starts in the second column and is wider than half its row. Mutation: the badge left before the title.

## Outcome (round 368, 2026-12-30) — 🟢 Done

On the page of 4,002 elements with two runs the finding's title stood in 5rem, on `main` since `UX-4484`. The page as it lands there, in the
font CI draws with: 3,579 px before, 2,579 after.

| mutation | reddened |
|---|---|
| the badge left before the title | `test_a_finding_that_is_still_open_keeps_its_title_s_line` |

**Deviation from the Required Fix:** none.
