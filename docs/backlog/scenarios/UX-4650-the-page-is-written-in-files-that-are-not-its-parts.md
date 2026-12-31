# UX-4650: the page is written in files that are not its parts

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-4635 | **Found by:** the plan of the new report page, 2026-12-31, chosen by the owner | **Serves:** R1, R3 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_part_owns_its_file.py`

## Motivation

One question of the page is drawn by code in up to six files, and three of those files are within twenty lines of the 1,500 a module may have. Two people who change two questions edit the same files. The new page is built by several sessions at once.

## Decomposition

surfaces: `outline.js`, `findings.js`, `part_first.js`, `part_time.js`, `part_machine.js`, `part_elements.js`, `part_compare.js`, `part_trust.js`, `perfetto_questions.js` in `bga/viewer/` (new), `decision.js` (gone), `ASSETS` in `tools/bga_view.py`, `tests/viewer_source.py`
inputs: the served page and the saved one; a run with one plane, two planes, a store
track: judgement

## Required Fix

Each part of the page is one module that holds its drawing, its blocks' answers and its own answer. The outline is data. No part imports another. The page draws the same text as before.

## Out of Scope

Any change to what the page shows.

## Acceptance Test

`tests/unit/test_a_part_owns_its_file.py`. Mutation: one part imports another.

## Outcome (round 379, 2026-12-31) — 🟢 Done

**Premise:** held — three modules stood at 1,484 to 1,500 lines of 1,500, and the drawing of one question was spread over up to six.

### The gap, measured

```text
$ wc -l bga/viewer/{structured,app,sections}.js        (c89d37e9d)
 1500 structured.js   1499 app.js   1484 sections.js
```

### After

```text
$ wc -l bga/viewer/{structured,app,sections,findings}.js bga/viewer/part_*.js
 1499 structured.js  1498 app.js  665 sections.js  778 findings.js
  496 part_compare  433 part_elements  736 part_first  166 part_machine  373 part_time  455 part_trust
$ nodes and height of three pages, before and after (Chromium, 1440)
 golden 2720/3761  macro_micro 6112/4913  two pages 5241/5162   the same on both; the text differs in temporary paths alone
```

Each part is one module with its drawing, its blocks' answers and its own answer; the outline is data in `outline.js`; `app.js` hands the parts to the boxes, so `chapters.js` imports none of them.

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| A1 | `part_machine.js` imports `part_time.js` | `test_no_part_imports_another[part_machine]` |
| A2 | the first part leaves `PAGE_PARTS` | `test_the_page_draws_every_part_s_answer` |
| A3 | `chapters.js` imports a part | `test_the_outline_and_the_boxes_know_no_part` |

### Deviation from the Required Fix

`structured.js` keeps its size: its cut (`cells.js`) comes with the table inside a row (`UX-4651`). Older tests read a module by the name it declares (`tests/viewer_source.py`), so the next move of a function does not touch them.
