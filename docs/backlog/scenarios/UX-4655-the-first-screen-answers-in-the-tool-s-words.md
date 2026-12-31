# UX-4655: the first screen answers in the tool's words

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-4651 | **Found by:** the plan of the new report page, 2026-12-31, chosen by the owner | **Serves:** R1, R2, R3, R4, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_first_screen_fits_any_build.py`

## Motivation

The diagnosis says "chain-bound from 90.0%". The fixes are a grid of their own, an asked dependency is another, a ranked fix a third. A failed build is offered savings. Naming a reader folds and tags the whole page.

## Decomposition

surfaces: `bga/viewer/part_first.js`, `lanes` in `drawings.js`, `fixRow` in `rows.js`, `applyRole` in `chapters.js` (gone), `style.css`
inputs: a build bound by its path, by its builders, by neither; a failed one; one plane and two; four elements; 1,440 and 390 px
track: judgement

## Required Fix

The length first, then two plain sentences chosen by the published diagnosis, the lanes, and one list of fixes in one kind of row: its bar shows what the fix takes off the build. A build whose builders set its length draws no path. A failed one names what failed and promises no saving. A reader gets a question and three answers under the picture, and the rest stays where it is. The published sentence, the rule and the commands stand in one fold.

## Out of Scope

The rows of the other questions (`UX-4656` on). How many elements never started, and the length of the last full build beside a failed one: no payload holds them.

## Acceptance Test

`tests/unit/test_the_first_screen_fits_any_build.py`. Mutations: the path is drawn on a build its builders set; a failed build keeps its plan; a bar's saving starts at the left; a phone shows every fix.

## Outcome (round 379, 2026-12-31) — 🟢 Done

**Premise.** Held. The first screen quoted the diagnosis with its threshold, and a failed build was ranked savings.

**The gap, measured.** Before, `macro_micro` opened with three grids for fixes, an asked dependency and ranked fixes; a build of 4,002 elements read 15,463 words in `main`.

**After.** One kind of row for all of them, in one card. The 487-element build says: 1 h 42 min; "One chain of 25 elements sets the length of this build"; three lanes; the dependency to ask about; five fixes with what each takes off. A build its builders set has one lane fewer and no plan; a failed one says "Failed after 46.1 s", names `lib-d.bst` and `tool-a.bst`, and has no saving. `main` of the 4,002-element build is within its 15,500 words. On paper the decision and its commands still take two sheets.

Mutations, on `tests/unit/test_the_first_screen_fits_any_build.py`:

| mutation | reddens |
|---|---|
| the path is drawn on a build its builders set | `test_a_build_bound_by_its_builders_draws_no_path` |
| a failed build keeps its plan | `test_a_failed_build_names_what_failed_and_promises_nothing` |
| a bar's saving starts at the left | `test_a_saving_is_drawn_where_it_comes_off` |
| a phone shows every fix | `test_a_phone_shows_three_fixes_and_never_scrolls_sideways` |

**Deviation.** No command to copy for a failed element: no payload holds one. A rule that ranks two fixes of a mixed list is written at the first, and the second names it. The accent-filled button is gone: every fix has the same "Copy".
