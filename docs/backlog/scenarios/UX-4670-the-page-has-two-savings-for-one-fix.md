# UX-4670: the page has two savings for one fix

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-4665 | **Found by:** a read of the exported pages of eight real captures before the next release, 2026-12-31 | **Serves:** R1, R2 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_fix_saves_one_figure_on_the_page.py`
**Raises:** `bga/schemas.py` - a description that says what the figure is of.

## Motivation

Where the builders set a build's length, the first screen prices a fix by a replay at them. An element's card and its recipe's page read what the fix takes off the critical path. On round 360's `the-rest` the first fix is gettext, 6.4 minutes, and its own page says:

```text
It is off the critical path, so making it faster saves nothing now.
```

All four such captures of round 360 do it, for 7 of their 12 listed fixes.

## Decomposition

surfaces: `savingSentence` in `bga/viewer/pairs.js` (new), its readers in `element.js`, `recipe.js` and `nav.js`, two titles in `bga/schemas.py`
inputs: a build that its builders hold, one that its path holds; a fix on the first screen, an element on the path and one off it that no replay priced; an element taken from the cache
track: bounded

## Required Fix

One sentence for the card and the page: the first screen's figure, the path's only where the path sets the length, and else that the fix was not priced, with the command that prices it. A figure of the path says that it is one.

## Out of Scope

A replay for every element, so that none is unpriced. The table "What is fixing each element in turn worth?", which says that it is about the path.

## Acceptance Test

On a build that its builders hold, the card and the page of the first fix say the first screen's figure, and an unpriced element is not said to save nothing. Mutations: the path's saving is read there; an unpriced element says "nothing".

## Outcome (round 380, 2026-12-31) — 🟢 Done

**Premise:** held, on `the-rest` and on a build of 11 elements at 2 builders in the guard.

```text
                                  before, card and page                         after
the-rest, gettext, fix 1          saves nothing now                             saves up to 6.4 min
the-rest, gcc, not listed         saves nothing now                             was not priced: bga whatif RUN --element components/gcc.bst replays one
giants-llvm, llvm, path-bound     saves up to 1 h 56 min                        the same
```

### Mutations verified red and reverted (6)

| # | mutation | reddened |
|---|---|---|
| B1 | the path's saving is read on any build | `test_the_paths_saving_is_the_builds_only_where_the_path_sets_its_length` |
| B2 | an unpriced element gets the path's sentence | the same, and `test_where_slots_set_the_wall_the_card_and_the_recipe_say_the_first_screens_figure` |
| B3 | the card does not read the replayed figure | `test_where_slots_set_the_wall_the_card_and_the_recipe_say_the_first_screens_figure` |
| B4 | the recipe's page reads the path | the same |
| B5 | a row stands out by the path on any build | `test_the_paths_saving_is_the_builds_only_where_the_path_sets_its_length` |
| B6 | a card calls the path's saving what a fix saves, on any build | `test_where_slots_set_the_wall_the_card_and_the_recipe_say_the_first_screens_figure` |

### Deviation from the Required Fix

None. An opened element's row and the column of the path are now titled "Fixing it shortens the path by". Where the path sets the length, the opened element keeps the element table's title, "A fix saves, alone" (`UX-1226`). The element table said the path's saving of a row on any build as well (`elementStandsOut`), and an older guard held it to that on a build that its scheduler holds; the guard now asks that no row there says one.
