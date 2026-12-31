# UX-4626: the time chapter opens on a bar of one colour

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4496 | **Found by:** the sixth review of the two-plane page, 2026-12-31, chosen by the owner | **Serves:** R1, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_page_opens_on_one_plan.py`

## Motivation

On a build whose path is 99.4% of the wall clock the chapter opens on a bar of one colour. Under its drawings stand seven small lines, "as a table of 31 rows" and the like, that a reader passes to reach the next question.

## Decomposition

surfaces: `renderOverview` in `bga/viewer/views.js`, `TWINS`, `gatherTwins` and `theRest` in `bga/viewer/chapters.js`, `ONE_COLOUR` in `bga/viewer/format.js`, styleguide §3r
inputs: one part at 90% and at less; no path; no attribution; a link to a block under the fold, Expand all, paper
track: mechanical

## Required Fix

In `bga/viewer/chapters.js` the chapter's sentence says every part of the wall clock where one is 90% or more, and `bga/viewer/views.js` draws no bar there. The figures and tables behind the path are one line.

## Out of Scope

The other chapters' drawings.

## Acceptance Test

`tests/unit/test_the_page_opens_on_one_plan.py`: no bar where one part is 90% or more and the sentence says each other part, a bar where none is, and one line that holds the path's blocks. Mutation: the bar always drawn.

## Outcome (round 372, 2026-12-31) — 🟢 Done

The time chapter of `fdsdk@798668ba`, exported as in `UX-4624`:

```text
                                   before   after
sections in the chapter                13       7
small lines under its drawings          7       1
the bar, 99.4% of it one part       drawn   a sentence
```

The acceptance test is `python3 -m pytest -q tests/unit/test_the_page_opens_on_one_plan.py`: 34 passed in 14.33 s.

The sentence names each other part of the wall clock with its time, so nothing the bar's key said is lost. Below 90% the bar is drawn as before.

| mutation | reddened |
|---|---|
| the bar is always drawn | `test_the_page_opens_on_one_plan.py`, a bar of one colour |
| the sentence leaves out the rest | the same, every part |
| it names one part of the rest | the same |
| the path's figures keep their lines | the same, one line |
| a landing reads its place before its first frame | `test_focus_is_one_step_back.py`, in DejaVu Sans |

With the page shorter, Back from Focus on a card landed 26 px off at 1,440 px. `UX-4623`'s first-frame reading of a landing settles it.

**Deviation from the Required Fix:** none.
