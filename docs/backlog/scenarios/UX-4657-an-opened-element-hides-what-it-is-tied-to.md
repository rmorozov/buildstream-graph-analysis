# UX-4657: an opened element hides what it is tied to and never says what became of it

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-4656 | **Found by:** the plan of the new report page, 2026-12-31, chosen by the owner | **Serves:** R2 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_opened_element_says_what_became_of_it.py`

## Motivation

A reader who opens an element asks what became of it, what a fix gives and what a change to it does. The card begins with lines of advice, keeps what the element needs and what needs it behind "Connections", never says what a change to it rebuilds outside "All figures", and gives its marks three buttons.

## Decomposition

surfaces: `bga/viewer/element.js`, the marks in `wireFocusAndMarks` of `bga/viewer/app.js`
inputs: an element that was built and one that was not; on the path and off it; with a measured wait and without; with no program read; with no neighbour, 12, and more; one plane and two; a mark set, changed, taken back, and read from a link
track: judgement

## Required Fix

One line first: what it ran and waited, or that it was not built, and what making it faster saves. What ran stands beside what a change to it rebuilds, what it needs and what needs it, twelve names each with the rest a filter of the table. A command to copy, a button that shows only it, and one list for its mark.

## Out of Scope

The page of one recipe and the link to it (`UX-4664`).

## Acceptance Test

`tests/unit/test_an_opened_element_says_what_became_of_it.py`. Mutation: the needs go back behind a fold; the verdict moves under the advice.

## Outcome (round 379, 2026-12-31) — 🟢 Done

**Premise:** held — and a card built when a link asked for it was wrong as well: "Also in" linked letters of the blocks' names.

### The gap, measured

```text
the largest page the volume guard reads: #element-layer19-mod011-bst, a card built on demand
<p class="where muted">Also in: <a href="#b">o</a> · <a href="#c">u</a> · <a href="#e">l</a> · <a href="#w">a</a></p>
24 cards drawn at once, 3,038 words, 127 a card
```

### After

```text
Also in: What does everything wait on? · Which elements changed · How much of the run did each task hold?
12 cards drawn at once, 1,680 words, 140 a card
```

The first line says what it ran and waited, or that it was not built, and what making it faster saves. What ran stands beside what a change to it rebuilds, what it needs and what needs it, twelve names each; the rest is the table, filtered. The controls are a command to copy, "Show only this" and one list for its mark. Twelve cards are drawn at once, not 24: one built on demand holds the same.

A link to a row lays out the block the row is in before it lands. The browser had put 600 px in its place and made that good after the landing, which moved the row off the screen.

### Mutations verified red and reverted (5)

| # | mutation | reddened in `test_an_opened_element_says_what_became_of_it.py` |
|---|---|---|
| A1 | the verdict under the advice | `test_its_first_line_is_what_became_of_it`, both widths |
| A2 | the needs behind a fold | `test_what_it_needs_and_what_needs_it_are_in_sight`, both widths |
| A3 | the rest of a long list not counted | the same, both widths |
| A4 | a change of the mark not heard | `test_a_mark_is_one_choice_and_can_be_taken_back`, both widths |
| A5 | "Also in" of a card built when asked given keys alone | `test_one_built_when_asked_names_where_else_it_stands`, both widths |

### Deviation from the Required Fix

None. A card is 13 words longer than it was, and half as many are drawn.
