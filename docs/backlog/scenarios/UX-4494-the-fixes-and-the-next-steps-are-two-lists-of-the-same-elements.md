# UX-4494: the fixes and the next steps are two lists of the same elements

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4490 | **Found by:** the third review of the new two-plane page, 2026-12-30, chosen by the owner | **Serves:** R1, R3, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_chapter_is_questions_and_answers.py`

## Motivation

"What to fix first" and "What should I run next?" stand side by side and name the same elements in two orders. On a build of 131 elements the decision is 568 words, and 2,229 px on a phone.

## Decomposition

surfaces: `renderDecision`, `actionRow` and `stepRow` in `bga/viewer/decision.js`, `commandLine` in `bga/viewer/controls.js`, `subsections` in `bga/viewer/nav.js`, `bga/viewer/style.css`, styleguide §3p
inputs: a step for a listed fix, one before the first fix, one after, a fix no step names; no fixes; no steps; paper; 390 px
track: mechanical

## Required Fix

In `bga/viewer/decision.js` one list: a published step stands in the row of the fix it runs, any other keeps its place among them, and each row carries its own command to copy.

## Out of Scope

Which fixes and steps are published, and their order.

## Acceptance Test

`tests/unit/test_a_chapter_is_questions_and_answers.py`: each published step is in the list once, in the row of the element it names or a row of its own, and every row with a command copies it. Mutation: a step left out of the row it runs.

## Outcome (round 368, 2026-12-30) — 🟢 Done

The same build of 131 elements, before (`bbe9cab21`) and after:

```text
                                  before    after
decision, words at 390               369      260
decision, px at 390                1,998    1,601
page as it lands, px at 1440       2,434    2,443
page as it lands, px at 390        4,323    3,925
```

| mutation | reddened |
|---|---|
| a step left out of the row it runs | `test_a_published_step_is_in_the_row_of_the_fix_it_runs` |
| every row copies the first command; no row holds the filled control | `test_every_row_copies_its_own_command_and_the_first_is_the_primary_one` |
| a capacity fix matched by its finding; a step not taken off the list; a row's step looked up again | `test_a_command_stands_in_the_row_of_the_fix_it_runs_and_no_other` |

The acceptance test, on the pages of `tests/pages.py`:

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_a_chapter_is_questions_and_answers.py
24 passed
```

A fix that no step names carries a command only in the shape of a step the payload publishes. A step that runs
no element's fix is matched by the fix its reason states, and used once. The outside review met a capacity-bound run whose two fixes share one
finding: `bga sweep` stood under "Remove `notparallel`" too, whose price it does not measure. That row has no command now.

The landed bound went down, 3,600 to 2,800 px. The pointer journey to the first Copy wheels 459 px on a phone, from 896.

**Deviation from the Required Fix:** none.
