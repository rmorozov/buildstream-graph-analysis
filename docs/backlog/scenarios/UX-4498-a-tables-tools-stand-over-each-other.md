# UX-4498: a table's tools stand over each other

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4491 | **Found by:** the fourth review of the two-plane page, at 1200 px, 2026-12-30 | **Serves:** R1, R3, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_chapter_is_questions_and_answers.py`

## Motivation

`UX-4491` put a table's tools on one line and let the strip's caption shrink past its own words. From 1,100 to 1,440 px the row count's list stood over the caption's last figure, by up to 117 px on the elements table.

## Decomposition

surfaces: `.table-tools .density` in `bga/viewer/style.css`
inputs: a table with a strip and one without; a long column name; 980 to 1440 px
track: mechanical

## Required Fix

In `bga/viewer/style.css` a caption takes no less than its words, and the strip gives way first; a line that still does not hold them wraps.

## Out of Scope

Which tools a table has.

## Acceptance Test

`tests/unit/test_a_chapter_is_questions_and_answers.py`: at 1200 px with every chapter open, no tool stands over another. Mutation: the caption may shrink to nothing.

## Outcome (round 368, 2026-12-30) — 🟢 Done

The tools of the 131-element build's tables, how far the caption's words passed their box and whether another tool stood there:

```text
table                      width   before        after
elements                    1200   117, over     none
elements                    1300    17, over     none
binary_cost                 1200    93, over     none
underutilized_intervals     1440    73, over     none
elements                    1440    none         none, still one line
```

| mutation | reddened |
|---|---|
| the caption may shrink to nothing | `test_no_tool_of_a_table_stands_over_another` |
| the note's first width back to 12rem, in the runner's font | `test_the_tools_above_a_table_are_one_line` |

In DejaVu Sans, the font CI draws in, the five tools of `binary_cost` then came to 1,007 px on a line of 996, and the last one wrapped. The
"Every row" note starts from 9rem now, and grows as before.

**Deviation from the Required Fix:** none.
