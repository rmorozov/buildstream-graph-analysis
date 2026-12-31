# UX-4496: three drawings show little

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4495 | **Found by:** the third review of the new two-plane page, 2026-12-30, chosen by the owner | **Serves:** R1, R3, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_chapter_is_questions_and_answers.py`

## Motivation

"Where the time went" is nine bars, most of them full or empty. "Choose the fixes" and "What if I fix these" are one question in two chapters. Element durations are a strip of ticks that does not say how many took long.

## Decomposition

surfaces: `renderOverview` in `bga/viewer/views.js`, `renderHorizon` in `bga/viewer/element.js`, `drawDurations` in `bga/viewer/sections.js`, `bga/viewer/style.css`, styleguide §3p
inputs: one bucket, eight; a plan with a fix left out of its middle; a ranked fix the plan does not hold; a build its capacity binds; an export, a server; durations of 0, all alike, over an hour; 390 px
track: mechanical

## Required Fix

In `bga/viewer/views.js` the build is one bar split by the published buckets, with a key. In `bga/viewer/element.js` the plan carries the boxes, and its first bar is the critical path. In `bga/viewer/sections.js` element durations are counted over fixed steps.

## Out of Scope

What the buckets and the plan are, and what `bga whatif` answers.

## Acceptance Test

`tests/unit/test_a_chapter_is_questions_and_answers.py`: the bar holds every bucket that is not nothing, by its figure; a fix left out dims the bars that assumed it and the answer follows; the counts are the published durations. Mutation: the bars stay lit.

## Outcome (round 368, 2026-12-30) — 🟢 Done

Before, "Where the time went" was nine bars, of which five stood full and four empty on the 131-element build. Now one bar holds the
published buckets, and the floors are under a fold. The choice of fixes is the plan itself: a box a row, all on.

| mutation | reddened |
|---|---|
| a small bucket left out of the bar | `test_the_bar_holds_every_bucket_by_its_figure` |
| the bars stay lit when a fix is left out; the first bar is the run and not the path | `test_the_plan_carries_the_boxes_and_its_answer_follows_them` |
| a duration of 0 left uncounted | `test_the_columns_count_the_published_durations` |

What joins the critical path after each fix, which no bar can say, is a fold under the plan.

**Deviation from the Required Fix:** none.
