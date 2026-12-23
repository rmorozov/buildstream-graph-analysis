# UX-2924: the chain folds by position and hides its second-longest element

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the `bga view` design review, round 266, 2026-12-23 (`/mnt/project-files/view-ui-review/round-266/`) | **Serves:** R1 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_size_decides_what_is_shown_first.py`

## Motivation

On F the chain has 13 elements. The drawing and the table show the first six and last three. Four of those are cached
and read "0.0 s". The four behind "+4 More" include `components/python3.bst`, 10.0 min, 18.5% of the path and the
second-longest. The section asks "Which elements are on the chain that binds?".

F, L, D: freedesktop-sdk captures 50603910266, 47211049173, 46757126385; S: `bga gen-synthetic --store --seed 1 --layers 40
--width 60 --workload binaries`; N: the 300-element project, 4 builders x 4 jobs on 4 cores. Page code: PR 470 at `8eaa1ca87`.

## Decomposition

surfaces: the chain drawing and `critical_path_detail`'s fold in `bga/viewer/`
inputs: a chain with cached elements at its head, one with none, one short enough not to fold
journey: which element do I shorten
gap: `UX-1210` fixed the fold's count, and the fold still picks by position

## Required Fix

The fold keeps the longest elements, in chain order. Cached elements collapse first, as one box with their count.

## Out of Scope

The chain's own order.

## Acceptance Test

On a planted chain with four zero-length heads and a long middle element the middle one is drawn at rest and the
heads are one box; folding by position reddens it.

## Outcome (round 268, 2026-12-23)

Before is `8eaa1ca87`, after is this commit; read in the browser and in `bga analyze`.

```text
F, 13 elements   before  first six and last three; python3.bst (10.0 min) behind "+4 More"
                 after   the nine with time drawn; "4 took no time (13 elements in all)"
D, 22 elements   after   "+3 More", "+2 More" where they stand; gcc.bst, gcc-base.bst, gcc-stage2.bst all drawn
```

Near-equal elements lie scattered, so nine picked draw their gaps too (18 of 22 rows): fewer are picked until the chain
fits eleven rows.

The table folds the same rows as the drawing; sorting the table opens every fold.

`python -m pytest -q tests/unit/test_size_decides_what_is_shown_first.py` prints `15 passed`; under each mutation:

| mutation | first red |
|---|---|
| nine picked whatever the gaps | `test_a_chain_of_near_equal_elements_folds_too` |
| fold by position | `test_a_folded_stretch_keeps_the_chains_order` |
| the box without its reason | `test_the_fold_keeps_the_longest_and_boxes_the_ones_that_took_no_time` |
