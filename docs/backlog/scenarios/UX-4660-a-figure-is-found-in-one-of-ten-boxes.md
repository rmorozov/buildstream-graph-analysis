# UX-4660: a figure is found in one of ten boxes, and the timeline opens on an essay

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-4658 | **Found by:** the plan of the new report page, 2026-12-31, chosen by the owner | **Serves:** R1, R2, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_every_figure_is_in_one_list.py`

## Motivation

What a run published and no drawing shows is spread over ten blocks and their folds. The checks are listed twice. A statement names its rule and not the figures it read. The page that opens the timeline explains itself for four paragraphs before its one button.

## Decomposition

surfaces: `part_trust.js`; `showTable`, `showNamed` in `structured.js`; the search and `go` in `app.js`; `perfetto.html`, `perfetto_questions.js`, `questions.js`
inputs: a run with and without Plane 2; checks that disagree; a statement with no named rule; a table inside a record; a search with no answer; a link to a table that is not drawn yet
track: judgement

## Required Fix

What was checked stands open. Under it, one row each: what does not agree, what each statement is based on, where and how the run was captured, and every figure of the run. That last one is a searched list of every published value, each table one press away and drawn on it. The search at the top finds a table by name. The timeline page says what it does in two lines; its questions copy without being opened.

## Out of Scope

`fingerprint`, which matches one analysis with another and answers nothing a reader asks. A finding is a card (`UX-4658`), so the list leaves both out.

## Acceptance Test

`tests/unit/test_every_figure_is_in_one_list.py`: the page's list against the payload's own leaves. Mutations: a payload key is skipped; a table opens empty; an old name dropped from a row.

## Outcome (round 379, 2026-12-31) — 🟢 Done

**Premise:** held — each of the 40 section names the three parts took over was a block of its own or a part of one.

### The gap and the close, measured

`macro_micro` lists 331 figures and 41 tables, the first 12 figures and every table's line in sight, a table drawn on its press. The chapter opened with its rows shut is 31 words before and 74 to 93 after, because what was checked now stands open.

A link to any of the 40 names still lands wherever the run published that key, in the golden run, `macro_micro` and a 120-element chain.

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| A1 | a payload key is skipped | `test_every_published_value_is_reached` |
| A2 | a table is pressed and nothing is drawn | `test_every_table_opens` |
| A3 | an old name is dropped from a row | `test_a_link_to_an_old_section_still_lands` |

### Deviation from the Required Fix

None. Looking at the page found two faults no guard saw: a statement's name ran into its sentence, and a row said that no CPU was read above the line that gave the total. The guard on old names found one more: a run with no cache record had nowhere for `fetch_build_overlap` and `wall_clock_share_us` to land.
