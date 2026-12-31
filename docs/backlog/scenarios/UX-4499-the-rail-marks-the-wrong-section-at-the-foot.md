# UX-4499: the rail marks the wrong section at the foot of the page

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4495 | **Found by:** the pointer journeys on the new page, whose last chapter showed no entries, 2026-12-30 | **Serves:** R1, R3, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_chapter_is_questions_and_answers.py`

## Motivation

The rail marks the section at the reading line. A page ends before its last sections reach that line, so a press on one of them left the mark on another, and a press on the last chapter left it folded in the rail. On the page as it was, 4 of 84 entries marked a neighbour; rows put more sections near the foot.

## Decomposition

surfaces: `scrollspy` in `bga/viewer/nav.js`, the entry's state in `bga/viewer/app.js`
inputs: an entry whose landing the page's end stops; one already on screen there; the last chapter; Back and Forward over a focus on a phone
track: mechanical

## Required Fix

In `bga/viewer/nav.js`, at the foot of the page the entry pressed is the one marked while its section is on screen. In `bga/viewer/app.js` a history entry keeps the chapter its rail listed, since on a phone an open rail stands above the report and moves it.

## Out of Scope

The reading line anywhere else on the page.

## Acceptance Test

`tests/unit/test_a_chapter_is_questions_and_answers.py`: each of the last eight entries and the last chapter, pressed in turn, carries the mark. Mutation: the reading line alone decides.

## Outcome (round 368, 2026-12-30) — 🟢 Done

Each entry of the rail pressed in turn, and the one marked 350 ms later:

```text
page                          entries   marked another, before   after
the 131-element build              84                        4       0
macro_micro                        66                        -       0
```

| mutation | reddened |
|---|---|
| the reading line alone decides; an entry already on screen says nothing | `test_the_rail_marks_what_was_pressed_at_the_foot_of_the_page` |
| Back and Forward leave the rail on the chapter last read | `test_the_narrow_rail_jump_box_keeps_the_place_read.py` |

The last was seen as a red before it was a mutation: Forward to a focused element left its bar 88 px above a phone's view.

**Deviation from the Required Fix:** none.
