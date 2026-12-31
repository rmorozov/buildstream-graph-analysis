# UX-4665: a recipe has no page of its own

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-4664 | **Found by:** the plan of the new report page, 2026-12-31, chosen by the owner | **Serves:** R1, R2 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_recipe_has_a_page_of_its_own.py`

## Motivation

The report answers for the build. Whoever owns one recipe finds its figures in a card, and can try nothing on it: the box under the critical path priced a dependency between two elements of the path, and no other.

## Decomposition

surfaces: `bga/viewer/recipe.js` (new) and its block in `style.css`; the wiring and the question's pairs in `app.js`; the link in `elementSection` of `element.js`; `renderEdgeWhatIf` in `part_first.js`, which goes
inputs: a recipe with no program read, one that was not built, one off the critical path; one of 131 and one of over 200; a saved page; Back, Forward, a pasted link, the header's search from the page; a late answer after a newer question; 390 px
track: judgement

## Required Fix

`#recipe-<name>` shows a page in the report's place: a choice of any recipe, its length and what stands out, when it ran, its kinds of work with a slider each, the answer of bga to a trial, what it needs with a way to try without it, what needs it, and every recipe on one map with the same as a list. A question is asked when a slider is let go. An opened element links to it. A saved page has it too, with the command in place of the trial. The box under the critical path goes, its question asked here for any dependency.

## Out of Scope

Trials of several recipes at once beyond "in every recipe". The command takes them (`UX-4664`).

## Acceptance Test

`tests/unit/test_a_recipe_has_a_page_of_its_own.py`, with the older guard of `?run=` (`test_a_trial_asks_the_build_on_screen.py`). Mutations: the page scales the element itself; it asks while a slider moves; `?run=` is dropped; a saved page has sliders; the report does not come back.

## Outcome (round 379, 2026-12-31) — 🟢 Done

**Premise:** held — no address named a recipe, and the 30 edges of the critical path were the only ones the page could price.

### The gap and the close, measured

The longest of 131 recipes of `20261230T030915Z`, with a trial answered:

| | limit | 1,440 px |
|---|---|---|
| height | 2,500 px | 2,344 px |
| words | 1,500 | 466 |
| controls | 150 | 71 |
| nodes | 1,500 | 356 |

### Mutations verified red and reverted (8)

| # | mutation | reddened |
|---|---|---|
| A1 | the page scales the element by the slider | `test_a_trial_is_asked_on_release_and_shown_as_it_was_answered` |
| A2 | it asks while the slider moves | the same |
| A3 | a saved page gets sliders | `test_a_saved_page_has_it_with_the_command_and_no_trial` |
| A4 | an opened element has no link | `test_every_way_in_and_the_way_back` |
| A5 | the report does not come back | the same |
| A6 | a press on the map opens the first dot | the same |
| A7 | `?run=` dropped | `test_a_recipes_trial_names_the_run_it_shows` |
| A8 | "deleted outright" comes before the runtime figure | `test_the_page_prices_a_dependency` |

### Deviation from the Required Fix

None. A6 first passed: the dot pressed was the first one drawn, and the guard now presses the last.
