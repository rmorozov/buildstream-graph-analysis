# UX-4662: a build that made nothing new does not say so

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-4661 | **Found by:** the comparison of the page with the commands, 2026-12-31, chosen by the owner | **Serves:** R1, R2 | **Topic:** viewer | **Area:** tools/bga_view.py | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_rebuilt_for_nothing_is_cutoffs_answer.py`
**Raises:** `tools/bga_view.py` - the documents a page asks for after it is drawn, each made once.

## Motivation

`bga cutoff` says of a real build that 4 h 58 min of its 5 h 27 min made what was already there: ruby changed, 131 elements were built again and 128 came out as before. The page of that build says none of it, and it is the largest saving there is.

## Decomposition

surfaces: `pair` in `bga/other_builds.py` (new), `later_payloads`, `_Handler._made` and `export` in `tools/bga_view.py`, `renderRebuilt` in `bga/viewer/part_compare.js`
inputs: no earlier build; one of the two that did not record its outputs; a pair the command refuses; nothing re-keyed; an earlier build opened with `?run=`; a saved page
track: judgement

## Required Fix

`cutoff.json` is `bga cutoff`'s document for this build and the one before it. It is offered where both recorded what they made, worked out when the page asks and once, and it goes into a saved page. The row gives the command's two totals, what changed itself, and where a build could have stopped. The rows of that list overlap, so the page adds nothing up.

## Out of Scope

Making BuildStream stop. A saving in waiting time: the command prices building.

## Acceptance Test

`tests/unit/test_rebuilt_for_nothing_is_cutoffs_answer.py`. Mutations: the page sums the rows itself; one build that recorded its outputs is enough to offer it.

## Outcome (round 379, 2026-12-31) — 🟢 Done

**Premise:** held — the page of that build named neither figure.

### The gap and the close, measured

On `20261230T030915Z` the row says "4 h 58 min of 5 h 27 min of building made what was already there", 131 elements with a new key and 128 as before: the totals `bga cutoff` prints. The document takes 0.9 s, once, after the page is drawn, and goes into that build's saved page (604,668 B, no limit passed).

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| A1 | the page sums the rows, which overlap | `test_the_answer_is_the_commands_total` |
| A2 | one build that recorded its outputs is enough | `test_the_server_makes_it_when_it_is_asked_for_and_says_why_it_cannot` |

### Deviation from the Required Fix

None.
