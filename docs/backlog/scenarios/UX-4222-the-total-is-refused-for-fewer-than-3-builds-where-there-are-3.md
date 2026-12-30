# UX-4222: the total is not judged "for fewer than 3 earlier builds" where there are exactly 3

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the second rehearsal, `UX-4220`, 2026-12-29 | **Serves:** R4 | **Topic:** guards | **Area:** bga | **Shape:** judgement | **Reading:** container

**Lows:** `report` · message

**Guard:** `tests/unit/test_the_total_says_how_many_builds_it_needs.py`

**Raises:** `bga/compare.py`, `bga/cli.py`, `bga/schemas.py`: the sentence, its count and the published key.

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

## Outcome (round 351, 2026-12-29)

The row now says, with 0, 2 or 3 such builds, "3 earlier builds on this kind of machine built the same elements, 4 are needed", and with 4 the total is judged. The count is published as `element_history.total_alike_n`.
Two more cases had the same untrue sentence. Without `--band-from-class` nothing was looked for, and the row says that. Where 4 or more built the same elements and too few of them took the baseline's stored output, it says that.

`python3 -m pytest -q tests/unit/test_the_total_says_how_many_builds_it_needs.py`: 6 passed in 1.73s. Its fixture is ten stored builds of the class, of which 3, then 4, built the same elements as the judged one; the comment's row in each case:

```text
3: | Wall-clock regression | not applied | 3 earlier builds on this kind of machine built the same elements, 4 are needed |
4: | Wall-clock regression | pass | +0.0s (+0.0%) — within the fixed 1% rule |
```

**Mutations**, each red: the baseline is not counted (2 failed); 3 are said to be enough (4 failed); a count is claimed where none was made (4 failed).
