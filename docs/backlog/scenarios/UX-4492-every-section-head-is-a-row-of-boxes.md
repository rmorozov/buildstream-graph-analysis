# UX-4492: every section head is a row of boxes

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4490 | **Found by:** the second review of the new two-plane page, 2026-12-30, chosen by the owner | **Serves:** R1, R3, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_page_says_each_thing_once.py`

## Motivation

Each of 56 section heads carries up to four bordered boxes: the arrow, the readers, `?` and "View as JSON". At 390 px a head takes three rows, and the title starts under its own arrow.

## Decomposition

surfaces: `headDoors` in `bga/viewer/format.js`, `bga/viewer/rawjson.js`, `bga/viewer/style.css`, styleguide §3o
inputs: a head with and without a description, a description inside a fold, a section with nothing to say, focus by keyboard, 390 px
track: mechanical

## Required Fix

In `bga/viewer/format.js` a section's `?` moves into its head, and in `bga/viewer/style.css` the head's controls lose their borders and its title stands beside its arrow. The JSON door reads `{ }` and keeps its name for a screen reader.

## Out of Scope

Which sections have a description, and the controls inside a section.

## Acceptance Test

`tests/unit/test_a_page_says_each_thing_once.py`: at both widths arrow, title and controls stand on one row, no head control has a border at rest, and `?` shows its description. Mutation: a door left under the head.

## Outcome (round 363, 2026-12-30) — 🟢 Done

A head with three doors took three rows at 390 px and takes one, with the readers under it. No control in it has a border at rest.

| mutation | reddened |
|---|---|
| a door left under the head; a `?` that leaves its fold shut; a border at rest; "View as JSON" in words; the title under its arrow | `test_a_head_is_one_row_and_its_controls_are_quiet` |

A `?` has two places now, the head's right end and the left edge above a block with no head. `test_a_control_class_sits_at_one_place` holds each.

The acceptance test, on the pages of `tests/pages.py`:

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_a_page_says_each_thing_once.py
12 passed in 4.37s
```

**Deviation from the Required Fix:** none.
