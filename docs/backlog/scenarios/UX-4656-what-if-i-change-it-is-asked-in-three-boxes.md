# UX-4656: what if I change it is asked in three boxes, away from the elements

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-4651, UX-4652 | **Found by:** the plan of the new report page, 2026-12-31, chosen by the owner | **Serves:** R1, R2, R3 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_every_list_of_elements_is_one_table.py`

**Raises:** `bga/schemas.py` - `_ranked_by`, and the three views of the elements the page had no list for.

## Motivation

"What if I change this?" is a chapter of its own with a box for an element, a box or a command for a source, and a list. "Which elements?" is another, with the one table that already holds what each element rebuilds, behind a list of seven views in the tool's words. A reader asks both of the same element.

## Decomposition

surfaces: `bga/viewer/part_elements.js`, `_ELEMENT_PRESETS` in `bga/schemas.py`, `presetTable` in `pairs.js`, `CHAPTERS` in `outline.js`, `ANSWERS_IN` in `findings.js`, `PARTS` and `gatherUnder` in `chapters.js`, `viewstate.js`
inputs: a run whose path sets its length and one it does not; one plane and two; a run with no shared source, no edge replayed; a short list of findings, which stands on the first page; a link from before to each block that goes
track: judgement

## Required Fix

One chapter, "Which elements, and what if I change one?". Its table is the only list of elements: six questions are buttons over it, a phone has them in a list, and its box is asked by name. Under it a row each for the graph's shape, the sources, the dependencies and the elements that wait for the most, and one for what else was found. Every link to a block that goes lands on the row that took it.

## Out of Scope

An opened element (`UX-4657`); the year's figures of an element, which no payload has yet (`UX-4662`).

## Acceptance Test

`tests/unit/test_every_list_of_elements_is_one_table.py`. Mutation: a second element table.

## Outcome (round 379, 2026-12-31) — 🟢 Done

**Premise:** held — two chapters asked two questions of the same elements, and the box, the command and the table each answered a part.

### The gap, measured

```text
the largest page the volume guard reads (4,002 elements, two planes, a store), text of <main>
before   15,463 words    chapter "change" 3 blocks, "elements" 8, a list of 7 views
the page of a real build of 487 elements (bga view RUN --export)
before   20,094 words    11,584 nodes    1,956 px at rest    184,491 page bytes
```

### After

```text
largest page   13,920 words
real build     18,205 words    10,180 nodes    1,896 px at rest    186,542 page bytes
```

These figures hold `UX-4657` too. One chapter, "Which elements, and what if I change one?": the table with six buttons over it and a seventh, "Costs most over a year", once a server has the year; its box takes a name; then a row each for the graph, the sources, the dependencies, what waits for the most, what could be merged, and "Also found". A finding a row answers with stands at that row's foot with its evidence. The old names (`#change`, `#rebuilds`, `#findings-elements` and the rest) land on the row that took them, open.

A shut row is laid out as the line it is. The stylesheet kept 600 px for each block out of sight, so a page of rows measured many screens taller than it is.

### Mutations verified red and reverted (5)

| # | mutation | reddened in `test_every_list_of_elements_is_one_table.py` |
|---|---|---|
| A1 | a second element table | `test_there_is_one_table_of_elements_on_the_page`, both widths |
| A2 | the old chapter's name kept nowhere | `test_the_chapter_on_a_change_is_gone_and_its_links_land`, both widths |
| A3 | the buttons drawn on a phone | `test_the_list_holds_every_view_and_a_phone_has_the_list_alone[390]` |
| A4 | every view in the first one's order | 3, among them `test_each_view_is_that_table_ranked_by_its_own_figure`, both widths |
| A5 | the year asked for and not added | `test_the_year_is_one_more_view_of_it_once_its_figures_come` |

### Deviation from the Required Fix

The page is 2,051 bytes larger, not smaller: the views, the year and the two new rows cost more than the chapter that went. A table of ten elements or fewer has no box (`UX-349`), so there the question is answered by its "Rebuilds" column and by the opened element.
