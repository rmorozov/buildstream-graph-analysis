# UX-2844: the capacity section and `bga sweep` print a row per element

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R1, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

On run N: 300 generated C++ elements, 4 builders x 4 jobs on 4 cores, cold, `bga analyze` prints 394 lines and 168 of
them are one advice:

```text
    m000.bst: max-jobs 4 -> 1: build 4.9 min -> at least 4.9 min (floor, +0 ms)
```

One more line, "Together (...)", names all of them, and "Unmeasurable at this epsilon" names 86. `bga sweep` prints a
row per builder count up to the task count: 604 rows at 302 elements and 2,411 lines at 2,402, where the curve is flat
after about 25. A full project is thousands of elements. The rows also say "max-jobs 4 -> 1" beside action 1, "remove
`notparallel`".

## Decomposition

surfaces: `bga/findings.py`'s capacity lines, `bga/report/text.py`'s epsilon and sweep tables
inputs: 3, 300 and 2,400 elements; rows with and without a price refusal
journey: the first report a new owner reads
gap: the text report grows with the graph where every other section has a top-N

## Required Fix

Rows priced alike collapse to one line with a count and the largest few named; the epsilon list is cut the same way;
the sweep stops once the replay has reached T∞ and says at which count. The JSON keeps every row.

## Out of Scope

The page's tables, which fold already (`UX-2853` holds the one that does not).

## Acceptance Test

The text report of the 2,402-element synthetic run stays under a fixed line bound and grows by none from 300 to 2,400
elements; printing every row reddens it.
