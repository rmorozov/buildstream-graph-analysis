# UX-2926: the ranked serial chains are forty pairs of a handful of elements

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the `bga view` design review, round 266, 2026-12-23 (`/mnt/project-files/view-ui-review/round-266/`) | **Serves:** R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_size_decides_what_is_shown_first.py`

## Motivation

"What does everything wait on?" ranks 40 chains on F, D and L. They name 6, 5 and 13 distinct elements under "Split
this first". On F the first seven rows are `cmake-stage1.bst`, six of them at 30.3 min because the other member is
cached and took no time. Of F's 40 chains, 39 have length 2. The table is most of a 3,657 px section.

F, L, D: freedesktop-sdk captures 50603910266, 47211049173, 46757126385; S: `bga gen-synthetic --store --seed 1 --layers 40
--width 60 --workload binaries`; N: the 300-element project, 4 builders x 4 jobs on 4 cores. Page code: PR 470 at `8eaa1ca87`.

## Decomposition

surfaces: `serial_chains` in the bottleneck analysis, its table
inputs: one element with many zero-length partners, disjoint chains, chains longer than two
journey: which chain do I split; `UX-830` asked for the ranking
gap: `UX-830` allowed overlapping chains, and the overlap is all that a real graph shows

## Required Fix

One row per element to split, with its heaviest chain; cached members do not make a new row. The table opens at the
page's ordinary bound.

## Out of Scope

The row height and bound alone, which `UX-2853` holds for another table.

## Acceptance Test

On a planted element with six zero-length partners the table has one row for it; restoring one row per pair reddens
it.

## Outcome (round 268, 2026-12-23)

Before is `8eaa1ca87`, after is this commit; read in the browser and in `bga analyze`.

```text
serial chains   before      after
F               40 rows     23
S               40 rows     40, each with its own split
```

`python -m pytest -q tests/unit/test_size_decides_what_is_shown_first.py` prints `14 passed`; under each mutation:

| mutation | first red |
|---|---|
| one row per pair | `test_one_element_to_split_is_one_row` |
| zero-time chains stay | the same |
