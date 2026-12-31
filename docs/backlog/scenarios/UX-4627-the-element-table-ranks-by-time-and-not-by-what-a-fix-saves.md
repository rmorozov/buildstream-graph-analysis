# UX-4627: the element table ranks by time, not by what a fix saves

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4624 | **Found by:** the seventh review of the two-plane page, 2026-12-31, chosen by the owner | **Serves:** R1, R3 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_page_answers_what_to_fix_and_change.py`
**Raises:** `bga/schemas.py` `tools/bga_view.py` - the first view names its second order; the budget's comment gains the line that says why it moved.

## Motivation

*Which element should I look at?* opens on the longest elements. On `fdsdk@798668ba` six of the first ten are off the critical path, so making one faster saves nothing. Five bands of controls stand over the first row.

## Decomposition

surfaces: `elementSaves`, `elementSignalTable` and `presetTable` in `bga/viewer/pairs.js`, `applyPreset` in `bga/viewer/tables.js`, `_ELEMENT_PRESETS` in `bga/schemas.py`, `bga/viewer/style.css`, styleguide §3s
inputs: a build the path sets and one its builders set; an element that saves nothing; a table short enough to have no box; another view; 390 px
track: mechanical

## Required Fix

In `bga/viewer/pairs.js` the main view shows what fixing an element saves and opens in that order where the critical path sets the length, says how many built elements save nothing, and holds its controls on one line, the rarer ones one press away.

## Out of Scope

What a saving is, and the other tables' tools.

## Acceptance Test

`tests/unit/test_the_page_answers_what_to_fix_and_change.py`: the first rows are the largest published savings, the order is time where the path does not set the length, and the tools are one line. Mutation: the order by time.

## Outcome (round 373, 2026-12-31) — 🟢 Done

How: `python3 -m tools.bga_view RUN --export page.html` on round 372's page and on this change. The build is `fdsdk@798668ba` of round 352, 131
elements built, a copy of which the tree does not carry.

```text
fdsdk@798668ba                                        before    after
first ten rows whose fix saves nothing                     6        0
px over the first row, 1200                              310      134
px over the first row, 390                               489      212
```

The table opens on gtk3, 5.9 minutes, where it opened on git, the longest at 24.5 minutes and worth 5.6. Under it stands *106 other elements built:
making one faster saves nothing now*, with a button that puts them by time.

```text
$ python3 -m pytest -q tests/unit/test_the_page_answers_what_to_fix_and_change.py
30 passed in 28.79s
```

| mutation | reddened |
|---|---|
| the order by time | `test_the_page_answers_what_to_fix_and_change.py`, last and says none |
| equal savings in no order | the same, the largest savings |
| the column where the path does not set the length | the same, the order is time |
| the count of the others is every element | the same, the largest savings |
| *See them by time* sorts another column | the same |
| the rarer tools stand open | the same, one line |
| a bar needs a figure in every row | the same, last and says none |
| the column's title is the old word | `test_an_element_card_is_a_row.py` |
| an element nobody priced counts as one that saves nothing | the guard, nobody priced |
| its cell says *none* | the same |

The last two were found in review: `bga` prices 64 elements of a path (`REALIZABLE_SAVING_CANDIDATES`), and the rest of a longer one read as saving
nothing. They say *not priced* now, and are counted apart.

Two passed the first form of the guard: it read the drawn rows only, where no two savings tie, and the bars only of a table that is cut.

**Deviation from the Required Fix:** the column *What stands out* left the table; an open element still says it.
