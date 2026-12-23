# UX-2940: a blast answer draws every element it rebuilds

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** a browser check of PR 487's page parts, round 276, 2026-12-23 | **Serves:** R2 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_blast_answer_opens_one_page_of_elements.py`

## Motivation

"What rebuilds if I touch this?" on a served page of run N (302 elements), asked `include/flags.yml`, which 65 elements read:
284 rows, a section 7,245 px tall at 1440. Since `UX-2845` an include has an answer, and an include is what reaches most of a
project. Styleguide §3k: every population opens at a named bound, and the step past it is bounded too.

## Decomposition

surfaces: `renderBlastTree` in `bga/viewer/views.js`
inputs: no tree; one page or fewer; more than one page, the last one short
journey: asking what a change rebuilds
gap: the table and the lists are bounded, the blast answer is not

## Required Fix

The answer draws one page of elements, nearest first, says which of how many, and steps both ways.

## Out of Scope

A filter on the answer.

## Acceptance Test

60 elements draw 25, each step replaces the page, the last step stops, and 25 elements draw no pager. A page that keeps the
rows before it reddens it.

## Outcome (round 276, 2026-12-23)

`python3 -m bga.cli view @last --no-browser` on run N with an include in 65 elements, read with Playwright:

| | before | after |
|---|---|---|
| rows drawn, section height at 1440 | 284, 7,245 px | 25, 1,077 px |
| section height at 390 | not read | 1,977 px |
| after 12 presses of Next | - | "276-284 of 284 elements", focus still on Next |

`python3 -m pytest -q -n0 tests/unit/test_a_blast_answer_opens_one_page_of_elements.py` prints `2 passed`; under each mutation:

| mutation | output |
|---|---|
| a page keeps the rows before it | 1 failed |
| Next steps past the last page | 1 failed |
| a pager on exactly one page | 1 failed |
