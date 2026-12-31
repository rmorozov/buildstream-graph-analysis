# UX-4634: the graph is seven figures, and two counts of its depth

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4622 | **Found by:** the ninth review of the two-plane page, 2026-12-31, chosen by the owner | **Serves:** R3 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_findings_stand_with_their_question.py`

## Motivation

*What shape is this dependency graph?* answers with seven figures and no drawing. It says 70 levels and 40 at once; the finding beside it and the element table say 84 levels and 38. Both are right: 250 of the build's 2,542 dependencies are for run time, and `graph_metrics` leaves them out without saying so.

## Decomposition

surfaces: `graphLevels` and `drawLevels` in `bga/viewer/pairs.js`, `foldFigures` and `SECTION_ANSWERS` in `bga/viewer/sections.js`, `max_depth` and `max_parallelism` in `bga/schemas.py`, `bga/viewer/style.css`
inputs: under eight levels, more, and more than there is room for; every element built and some; a path that stands on some levels; 390 px, dark, paper
track: mechanical

## Required Fix

In `bga/viewer/pairs.js` the graph is a bar a level: how many elements, how many this run built, and where the critical path stands. The sentence counts the same levels. In `bga/schemas.py` the two figures say they count build dependencies alone.

## Out of Scope

The values of `graph_metrics` in the JSON.

## Acceptance Test

`tests/unit/test_findings_stand_with_their_question.py`: the levels in the sentence, the bars and the published `unweighted_depth` are one count. Mutation: a level more.

## Outcome (round 375, 2026-12-31) — 🟢 Done

How: `python3 -m tools.bga_view RUN --export page.html` on round 374's page and on this change. The build is `fdsdk@798668ba` of round 352, 131
elements built, a copy of which the tree does not carry.

```text
fdsdk@798668ba                                before        after
levels, and the most in one, in the answer    70 and 40     84 and 38
the same in the element table                 84 and 38     84 and 38
figures in sight                              7             0, a drawing and one fold
```

| mutation | reddened |
|---|---|
| a level more than there are | `test_findings_stand_with_their_question.py`, one count of levels |
| every element is built | the same |
| the path is not marked | the same |
| every bar is as tall | the same |
| a shared bar is the tallest of all | the same |
| the figures stand loose | the same |
| the sentence counts build dependencies alone | the same |
| an element that was only fetched counts as built | the same |
| an element whose build failed counts as built | the same |
| a graph of three levels is drawn | `test_findings_stand_with_their_question.py`, a shallow graph is a sentence |
| a bar a level at any depth | `test_findings_stand_with_their_question.py`, a deep graph shares its bars |
| a shared bar does not say so | the same |

*Every element is built* passed the first form: both builds of the guard built everything. A third has one that was not, and one that was only fetched, which a review of the pull request found counted.

**Deviation from the Required Fix:** none.
