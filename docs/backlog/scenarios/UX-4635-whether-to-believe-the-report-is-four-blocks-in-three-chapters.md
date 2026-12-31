# UX-4635: whether to believe the report is four blocks in three chapters

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4622 | **Found by:** the ninth review of the two-plane page, 2026-12-31, chosen by the owner | **Serves:** R1, R4 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_findings_stand_with_their_question.py`

## Motivation

*How much of this can I believe?* gives a share and holds five blocks. *What this run supports* stands in the first chapter and *Which run is this?* is a chapter of its own. None says plainly what was checked and what to watch for.

## Decomposition

surfaces: `trustChecks` in `bga/viewer/pairs.js`, `foldFigures` in `bga/viewer/sections.js`, `gatherUnder` and the chapter table in `bga/viewer/chapters.js`, the question of `confidence` in `bga/schemas.py`
inputs: a sound run and one with every reason for doubt; one plane and two; a capture that says when it ran and one that does not; a contradiction found and none; 390 px
track: mechanical

## Required Fix

In `bga/viewer/pairs.js` one list says what was checked, a mark and a sentence a row, and each reason for doubt. In `bga/viewer/chapters.js` the chapter that said which run this is joins this one, and every other block of it is in one fold.

## Out of Scope

How confidence is worked out.

## Acceptance Test

`tests/unit/test_findings_stand_with_their_question.py`: a sound run says each check, and a doubtful one each reason. Mutation: a failed check that reads as passed.

## Outcome (round 375, 2026-12-31) — 🟢 Done

How: `python3 -m tools.bga_view RUN --export page.html` on round 374's page and on this change. The build is `fdsdk@798668ba` of round 352, 131
elements built, a copy of which the tree does not carry.

```text
fdsdk@798668ba                                before    after
chapters that say whether to believe it          3        1
blocks in sight once it is open                  5        2, the list and its findings
```

The list reads *All 131 recorded tasks were timed*, *CPU was read for 99.5% of processes*, *The records agree with each other*, and *It was not a full build*.

| mutation | reddened |
|---|---|
| half the tasks timed reads as good | `test_findings_stand_with_their_question.py`, a doubtful run says each reason |
| a tenth of the processes read reads as good | the same |
| a failed check reads as agreement | the same |
| a failed task is left out | the same |
| a warning on the machine counts as a contradiction | `test_findings_stand_with_their_question.py`, a warning is not a contradiction |
| a build cut short is not said | the same |
| a build that took work from the cache is not said | the same |
| *High confidence* of any run | the same |
| a clock compared on some tasks is said of all | `test_findings_stand_with_their_question.py`, a row says no more than was recorded |
| a run with no id reads as compared | `test_findings_stand_with_their_question.py`, a contradiction is counted alone |
| a run of no known mode says nothing | `test_findings_stand_with_their_question.py`, a run of no known mode |
| a run with one plane does not say what is missing | `test_findings_stand_with_their_question.py`, a run with no Plane 2 |
| a capture with no time says *Captured* all the same | `test_findings_stand_with_their_question.py`, a sound run says so |
| the other blocks stand loose | `test_findings_stand_with_their_question.py`, the other blocks are in its fold |
| a proof stands two folds deep | the same |
| a part of a part stands under it | the same |
| a link into a block a reader shut leaves it shut | `test_findings_stand_with_their_question.py`, a reader's own block is in sight |

*A part of a part* passed the first form, which counted folds and not blocks. The link was a fault an older guard found: with a reader picked, the first
step's link landed on nothing.

**Deviation from the Required Fix:** none.
