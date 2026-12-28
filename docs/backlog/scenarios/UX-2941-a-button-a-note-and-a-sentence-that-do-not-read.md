# UX-2941: a clipped copy button, a note stuck to its button, and a sentence that repeats itself

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** a browser check of PR 487's page parts, round 276, 2026-12-23 | **Serves:** R1, R2 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_controls_words_fit_and_stand_apart.py`, `tests/unit/test_blast_names_what_an_include_rebuilds.py`

## Motivation

On run F (freedesktop-sdk), exported, at 390 px with a touch pointer: the "Copy command" button beside a long command on a
finding is squeezed until its words leave it by 16 px ("Copy comman"). On the first row of "What to fix first" the note reads
"Investigate in Perfettono process rows: raw Plane 2 log not kept". `bga blast project.conf` says "project.conf is
project.conf: a change to it can re-key every element".

## Decomposition

surfaces: `bga/viewer/style.css`; `_readers` in `bga/blast.py`
inputs: a command wider than its row; a note after a button; a target that is project.conf or a refs file
journey: copying a command on a phone; reading the first row; asking about project.conf
gap: three places where the parts are right and the line is not

## Required Fix

The command scrolls and its button keeps its width, the note stands off the button, and the sentence names the file once.

## Out of Scope

The row's own wrapping.

## Acceptance Test

At 390 px a long command leaves its button's words inside it, a note starts 6 px or more after its button, and
`bga blast project.conf` names the file once. Dropping any of the three reddens a guard.

## Outcome (round 276, 2026-12-23)

Run F and run N, read with Playwright:

| | before | after |
|---|---|---|
| words past the button's edge, 390 px | 16 px, and 2 px on two more findings | 0 on all four |
| first row | "Perfettono process rows" | a gap of 8 px |
| `bga blast project.conf` | "project.conf is project.conf: a change to it" | "project.conf: a change to it can re-key every element" |

The two guards print `72 passed`; under each mutation:

| mutation | output |
|---|---|
| the button may shrink | 1 failed |
| the note's margin dropped | 1 failed |
| the sentence as it was | 1 failed |
