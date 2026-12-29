# UX-4222: the total is not judged "for fewer than 3 earlier builds" where there are exactly 3

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the second rehearsal, `UX-4220`, 2026-12-29 | **Serves:** R4 | **Topic:** guards | **Area:** bga | **Shape:** judgement | **Reading:** container

**Lows:** `report` · message

**Guard:** none — open, no guard named yet

## Motivation

`night18-one-x2` of [round 348](../../audits/round-348.md) ran on an EPYC 9V45, as nights 3, 4 and 5 had, all with the same 59 elements. Its comment says:

```text
| Wall-clock regression | not applied | fewer than 3 earlier builds on this kind of machine built the same elements |
```

Three did. One of them is the baseline and the band needs 3 besides it, so 4 are needed, as [`pilot.md`](../../guides/pilot.md) says. A reader who counts the kept bundles finds the sentence untrue.

## Decomposition

surfaces: `bga/compare.py`
inputs: 0, 2, 3 and 4 earlier builds of the same elements on one kind of machine
track: judgement by the tool's reading; one sentence changes

## Required Fix

The sentence gives the number needed and the number found, with the baseline counted in: "3 earlier builds on this kind of machine built the same elements, 4 are needed".

## Out of Scope

How many builds the band needs.

## Acceptance Test

With 3 earlier builds the comment says 3 found and 4 needed; with 4 the total is judged. Mutation: the count without the baseline (red).
