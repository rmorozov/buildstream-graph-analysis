# UX-2925: a table inside a definition list is held to prose width, and its answer column is off screen

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the `bga view` design review, round 266, 2026-12-23 (`/mnt/project-files/view-ui-review/round-266/`) | **Serves:** R1, R2 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_layout_yields_to_what_it_holds.py`

## Motivation

At 1440 on F, "What does one shared resource rebuild?" is a 1,021 px table in a 681 px box with 154 px free on its
right. The hidden columns are Blast elements, Blast count, By element kind, Building count and Assembling count, and the count is the
answer. In "What does everything wait on?" the Members column shows one letter a line, 930 px in 681, with 175 px
free. The cap is `p, li > p, dd { max-width: 72ch; }`, meant for prose (§4f). Lifting it on those cells gives 835 and
857 px, so a column order or a stacked layout is needed as well.

F, L, D: freedesktop-sdk captures 50603910266, 47211049173, 46757126385; S: `bga gen-synthetic --store --seed 1 --layers 40
--width 60 --workload binaries`; N: the 300-element project, 4 builders x 4 jobs on 4 cores. Page code: PR 470 at `8eaa1ca87`.

## Decomposition

surfaces: `bga/viewer/style.css`'s `dd` rule, the two tables' column order
inputs: a nested table narrower than its box, one wider, one wider than the page; 1440 and 390
journey: what does this change rebuild
gap: a rule for sentences also binds tables

## Required Fix

A `dd` that holds a table takes the width of the section, and the column that answers the question comes before the
ones that explain it.

## Out of Scope

The element table, which is 1,142 px in the full 1,024 and hides its last column.

## Acceptance Test

At 1440 on a run with shared sources the Blast count head lies inside its box, and so does Members; restoring the cap
or the order reddens it.

## Outcome (round 268, 2026-12-23)

Before is `8eaa1ca87`, after is this commit; read in the browser and in `bga analyze`.

At 1440 on F, `resource_blast` had Blast count past the right edge of a 681 px box, and Members wrapped at one letter a line.
After, both columns end inside their box and the cell leaves under 40 px of its section free.

`python -m pytest -q tests/unit/test_the_layout_yields_to_what_it_holds.py` prints `7 passed`; under each mutation:

| mutation | first red |
|---|---|
| the 72ch cap on a cell with a table | `test_the_answers_column_is_inside_its_box` |
| the explaining columns first | `test_the_answers_column_comes_before_the_ones_that_explain_it` |
| names break by letter | `test_a_name_in_a_nested_table_breaks_between_words` |
