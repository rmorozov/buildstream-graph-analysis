# UX-4663: no page speaks for all the builds

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-4662 | **Found by:** the comparison of the page with the commands, 2026-12-31, chosen by the owner | **Serves:** R2, R4 | **Topic:** viewer | **Area:** bga/viewer/many_page.js | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_year_loads_after_the_page.py`
**Raises:** `tools/bga_view.py` `bga/capacity_model.py` `bga/moves.py` - two more of those documents and the page's two files; the machines for three rates a day; a replay already made is read, not made again.

## Motivation

How long a build can take at worst, how many machines a day needs, what a year of changes cost and what to change in the graph first are answered by `bga snapshot`, `bga churn`, `bga moves` and `bga release-trend`, each in a terminal. On 48 stored builds the middle review build takes 11.6 min on one kind of machine and 49 min on another, and nothing on the page says so.

## Decomposition

surfaces: `bga/viewer/many.html` and `bga/viewer/many_page.js` (new); `store` and `year` in `bga/other_builds.py`; `fleets` in `bga/capacity_model.py`; `read` in `bga/moves.py`, which takes a replay already made; `serve` in `tools/bga_view.py`
inputs: one kind of build and two; a machine with two builds and with 65; no kind with ten; a queue that never ends; no git log; a year that refuses; no release named; a page opened from an earlier build
track: judgement

## Required Fix

A page of its own, linked from the report. `many.json` draws it from the store in 0.1 s: lengths by machine, the longest build, the machines for 100, 200 and 400 builds a day, the cache and the releases. `year.json` replays the project's git log in 12 s, so the page asks for it once it is on screen, two requests share one replay, and the server answers everything else meanwhile. No middle stands over two kinds of machine. Any stored build can be opened, not the last twelve alone.

## Out of Scope

A saved file of it. Money. The link in the build picker, which is the first screen's.

## Acceptance Test

`tests/unit/test_the_year_loads_after_the_page.py` and `tests/unit/test_all_builds_are_told_by_machine.py`. Mutations: the year is awaited before the page is drawn; two requests replay twice; a middle over two builds; one machine more than the wait needs; the marks squeezed beside the text on a phone.

## Outcome (round 379, 2026-12-31) — 🟢 Done

**Premise:** held — each of the four commands answers in a terminal alone.

### The gap and the close, measured

48 finished builds of one project:

| | measured | limit |
|---|---|---|
| `many.json` | 0.08 s, 8.3 KB | 100,000 B with the year |
| `year.json` | 11.5 s, 47 KB | |
| drawn, before the year is made | 0.2 to 0.3 s | |
| height at 1,440 px, all shut | 1,032 px | 2,000 px |
| nodes, controls, words | 425, 33, 276 (800 with all open) | 1,500, 100, 1,500 |
| sideways scroll at 1,440 and 390 px | none | none |

### Mutations verified red and reverted (5)

| # | mutation | reddened |
|---|---|---|
| A1 | the year is awaited before the page is drawn | `test_the_page_is_drawn_before_the_year_is_made` |
| A2 | no lock: two requests replay twice | `test_the_year_is_made_once_and_the_server_answers_meanwhile` |
| A3 | a middle over two builds | `test_no_middle_stands_over_two_machines` |
| A4 | one machine more than the wait needs | `test_the_fewest_machines_within_the_wait_are_the_answer` |
| A5 | the marks beside the text on a phone | `test_the_page_is_drawn_before_the_year_is_made` |

### Deviation from the Required Fix

None. On a phone the marks of a machine stood in the text's column, 24 px wide: found by looking, now in the guard.
