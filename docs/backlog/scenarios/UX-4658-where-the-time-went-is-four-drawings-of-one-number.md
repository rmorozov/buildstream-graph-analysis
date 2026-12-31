# UX-4658: where the time went is told four times, and what was found stands apart from it

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-4653 | **Found by:** the plan of the new report page, 2026-12-31, chosen by the owner | **Serves:** R1, R3 | **Topic:** viewer | **Area:** bga/viewer, bga | **Shape:** judgement | **Reading:** container

**Raises:** `bga/shown.py` — the steps of a length, kept out of `bga/analyzer.py`

**Guard:** `tests/unit/test_every_finding_has_a_seat.py`, `tests/unit/test_the_steps_of_a_length_add_up.py`

## Motivation

The chapter opens on an overview, a chain of boxes, a table of the same chain and a split of the same total. What the run found about the time is a list of cards beside them, so a reader meets a number, then its judgement elsewhere. "How long does an element take" is a strip of percentiles that no sentence can be read off.

## Decomposition

surfaces: `part_time.js`; `asked`, `foundCard`, `alsoFound`, `wholeTable` in `findings.js`; `duration_steps` in `bga/shown.py` and its key in `bga/schemas.py`; the calls in `app.js` and `sections.js` the rows replace
inputs: a run with and without Plane 2; a run where nothing took any time; one that failed; a finding of every kind; an old link to a block that is gone
track: judgement

## Required Fix

One row a question, each saying its answer while it is shut: the path, the programs, what is big off the path, how long an element takes, what was lost outside building, what came from the cache. A finding is one card, under the row it answers. What no row answers is one last row, "Also found". An old link lands on the row that says it now. The steps of a length are published, never counted on the page.

## Out of Scope

The machine (`UX-4659`); the list of every figure and the timeline's questions (`UX-4660`).

## Acceptance Test

`tests/unit/test_every_finding_has_a_seat.py`: a run rewritten to hold every kind of finding the analysis can make. Mutation: two ids dropped from "Also found". `tests/unit/test_the_steps_of_a_length_add_up.py`. Mutation: an element on a step's edge is counted in both.

## Outcome (round 379, 2026-12-31) — 🟢 Done

**Premise:** held — the overview, the chain of boxes, its table and the split of the total each said the same 43.2 s of `macro_micro`.

### The gap and the close, measured

Three exports of `bga view`, the joined parts of the round without this chapter and with it (`UX-4658` to `UX-4660` together, 1,440 px):

| | before | after |
|---|---|---|
| nodes, golden | 2,661 | 2,046 |
| nodes, `macro_micro` | 6,180 | 4,790 |
| nodes, a field build | 10,075 | 7,055 |
| words of this chapter opened, its rows shut: golden, `macro_micro`, field | 112, 210, 209 | 110, 168, 179 |
| exported bytes, `macro_micro` | 465,373 | 468,098 |

A run given one finding of every kind (over 60, one of them unknown to the page) shows each once, in sight, in the chapter whose question it answers.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| A1 | "Also found" leaves out two ids, one of them unknown to the page | `test_each_stands_once_and_in_sight`, `test_each_is_under_its_question`, `test_an_old_link_opens_the_row_that_says_it` |
| A2 | an element on a step's edge is counted in both steps | `test_each_element_is_in_one_step` |

### Deviation from the Required Fix

The bytes grew by 2.7 KB on `macro_micro` where the plan hoped for 5 KB less: about 1.7 KB is schema text for the published steps, the rest the rows' own code. A row's menu copies its findings as JSON, which the old blocks did with a button each.
