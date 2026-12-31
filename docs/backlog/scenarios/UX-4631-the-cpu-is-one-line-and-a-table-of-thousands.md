# UX-4631: the CPU is one line and a table of thousands

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4627 | **Found by:** the eighth review of the two-plane page, 2026-12-31, chosen by the owner | **Serves:** R1, R3 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_fix_says_why_it_is_slow.py`

## Motivation

On `fdsdk@798668ba` 239 programs took 5.8 hours of CPU. The time chapter says one of them in a line, *lto1*, which says nothing to a reader who does not build compilers, and holds the rest in a table of 3,628 rows. A histogram of how long elements took has the chapter's largest drawing.

## Decomposition

surfaces: `foldFigures` and `SECTION_ANSWERS` in `bga/viewer/sections.js`, `programRows` in `bga/viewer/pairs.js`, the time chapter and `foldParts` in `bga/viewer/chapters.js`, the question of `binary_cost` in `bga/schemas.py`
inputs: a build with CPU by program and one without; one program and many; a program one element ran; a name the page knows and one it does not; 390 px
track: mechanical

## Required Fix

In `bga/viewer/sections.js` *What was the CPU doing?* stands after the critical path: the programs that took half the CPU in a sentence, the six costliest and the others as bars, each in plain words with the element that spent most of it, and both tables in one fold. The durations are a row with its answer.

## Out of Scope

What a program's CPU is, and the two tables.

## Acceptance Test

`tests/unit/test_a_fix_says_why_it_is_slow.py`: the rows are the published figures, largest first, and add up to all of them. Mutation: the others left out.

## Outcome (round 374, 2026-12-31) — 🟢 Done

How: `python3 -m tools.bga_view RUN --export page.html` on round 373's page and on this change. The build is `fdsdk@798668ba` of round 352, 131
elements built, a copy of which the tree does not carry.

```text
fdsdk@798668ba                                before    after
programs the chapter names in sight, of 239      1        6, and the 233 others
share of the 5.8 hours of CPU they add up to  34.1%     100%
drawings of how long elements took, in sight     1        0, a row with its answer
```

The question answers *Two binaries took 62.8% of the 5 h 49 min of CPU: lto1 (link-time optimization) and cc1 (C compiler)*. Each bar says which element spent most of it. A name the page does not know stands alone.

| mutation | reddened |
|---|---|
| the others are left out | `test_a_fix_says_why_it_is_slow.py`, the costliest, then the others |
| the others' count | the same |
| a share of the first program, not of all | the same |
| the last element, not the one that spent most | the same |
| *all in* is lost where one element ran it | the same |
| the plain words are lost | the same |
| the block stands elsewhere in the chapter | the same |
| every bar is as wide | the same |
| the sentence stops before half | `test_a_fix_says_why_it_is_slow.py`, the ones that took half |
| the tables stand loose | the same |
| the spread of durations stands open | `test_a_fix_says_why_it_is_slow.py`, a row with its answer |

The last passed the first time it was tried: the spread has no lanes, so naming it among the drawn blocks changed nothing. Naming its histogram too does.

**Deviation from the Required Fix:** none.
