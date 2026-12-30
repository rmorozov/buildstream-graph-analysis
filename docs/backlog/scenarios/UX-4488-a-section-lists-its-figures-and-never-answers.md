# UX-4488: twenty-two sections open with figures and no answer

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1151 | **Found by:** the review of the new two-plane page, 2026-12-30, chosen by the owner | **Serves:** R1, R3, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Raises:** `tools/bga_view.py` - the budget's comment gains the line that says why it moved.
**Guard:** `tests/unit/test_an_element_card_is_a_row.py`

## Motivation

A section's heading is a question. On the same build 22 of 56 answer it with a list of up to 20 figures and no sentence, and 130 of those figures come after the third.

## Decomposition

surfaces: `SECTION_ANSWERS` and `render` in `bga/viewer/sections.js`, styleguide §3n, `PAGE_BUDGET_B`
inputs: a block with an answer, with a drawing that says one, with none; five figures and four; a table among them; a field that is absent
track: mechanical

## Required Fix

In `bga/viewer/sections.js` a block of figures says its answer in one sentence read off published fields. More than four figures, or a table among them, fold under it.

## Out of Scope

The figures themselves. The blocks that say what ran and who wrote the page.

## Acceptance Test

`tests/unit/test_an_element_card_is_a_row.py`: every fold stands under a sentence or a drawing and says how many figures it holds, and no answered block leaves more than four open. Mutation: a fold with no answer above it.

## Outcome (round 362, 2026-12-30) — 🟢 Done

The page's own half reads 180,294 B, and `PAGE_BUDGET_B` moved 178,000 -> 182,000.

| mutation | reddened |
|---|---|
| a block with no answer folded | `test_a_block_of_figures_folds_under_what_it_says` |
| an answered block left open | the same |
| a table an answer reads dropped with it | `test_the_table_has_five_rows_and_folds_its_members` |
| the ? left above the curve, away from its figures | `test_its_door_stands_just_before_it`, `test_a_control_class_sits_at_one_place` |
| a projection said as a saving, twice; a capacity share said as time; a tie unsaid | `test_an_answer_says_what_its_field_measures` |
| a door left with no sentence | `test_every_door_on_the_page_opens_its_own_sentence` |

Older guards found the first form dropping what an answer reads: the ranked chains, the choke points and the joint elements were gone from
the page. A list or a block now stays; only a figure the sentence says is dropped.

The acceptance test, on the pages of `tests/pages.py`:

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_an_element_card_is_a_row.py
13 passed in 4.57s
```

The review found the joint saving said as a promise. Every answer was read again for that: the joint saving and the critical path's own
figure now say they are projections with the elements at no time, the floor names the resources it holds on, and the graph's widest level
is no longer called the most that could run at once. A third review found three more, so every answer was read against its field's definition;
the table is in `docs/audits/round-362.md`, and `test_an_answer_says_what_its_field_measures` holds the sentences.

A block's ? is now under the press that opens its figures: the rail journey is 1.9 to 4.2 bits longer, and `MEASURED` says so.

**Deviation from the Required Fix:** the page's byte budget moved.
