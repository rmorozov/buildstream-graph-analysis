# UX-2844: the capacity section and `bga sweep` print a row per element

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R1, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_capacity_bound_run_is_priced_at_its_builders.py`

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

## Outcome (round 263, 2026-12-23)

`$R` is `.bga/runs/20261223T062136Z` of the walk's 300-element project (`plane2.json` sha256 `e9af795e990ec8d7`); before is main `d2772dcd3`.

```text
command | wc -l                               before   after
bga analyze $R/run --plane2 $R/plane2.json      392     230
bga analyze, 2,402 elements (gen-synthetic)     197     202   (no Plane 2 widths there; the 5 lines are UX-2841's)
bga sweep, 302 elements                         613      27
bga sweep, 2,402 elements                      2411      51
```

The five costliest `max-jobs` changes are named and the rest counted with their largest cost; the unmeasurable list names
eight; the sweep prints 16 rows, then one per 1% of movement, and the last. The JSON keeps every row.

`python3 -m pytest -q -n0 tests/unit/test_a_capacity_bound_run_is_priced_at_its_builders.py` prints `13 passed`; under each mutation:

| mutation | output |
|---|---|
| every `max-jobs` row printed | 1 failed: the growth from 300 to 2,400 |
| every sweep row printed | 2 failed: both sweep sizes |

Deviation: the sweep still computes every row, since the JSON publishes them; only the text is cut.
