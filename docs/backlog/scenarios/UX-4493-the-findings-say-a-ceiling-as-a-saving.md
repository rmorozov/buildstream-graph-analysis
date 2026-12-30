# UX-4493: the findings say what a fix saves, and it is a ceiling

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-4486 | **Found by:** the review of pull request 613, 2026-12-30 | **Serves:** R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Lows:** `report` · message

**Guard:** none — open, no guard named yet

## Motivation

A saving is a replay with the element at no time at all, so no fix saves more. The page's own words say "saves up to" since round 362. The sentences the analysis writes do not, and the page and the terminal both print them:

```text
bga/findings.py     "-> fixing it saves 5.9 min (5.8% of the build)", "-> fixing it shortens the path by 5.9 min"
bga/findings.py     "22.8 min (22.3% of the build) is what these 3 are worth together"
bga/findings.py     "components/gtk3.bst is the first thing to fix, worth 5.9 min"
bga/correlate.py    "fixing it is worth 4.6 min (4.5% of the build)", "fixing it shortens the path by 4.6 min"
```

## Decomposition

surfaces: `bga/findings.py`, `bga/correlate.py`, `bga/schemas.py`, the pasted blocks of `docs/guides/`, `tests/fixtures/golden/`
inputs: a chain-bound run, one priced at its builders, one with a CPU floor that caps the saving, a joint saving that compounds
track: judgement

## Required Fix

In `bga/findings.py` and `bga/correlate.py` a saving is said as "up to", and the published descriptions of `saving_us` and `joint_saving_us` in `bga/schemas.py` say that it assumes no time at all.

## Out of Scope

The figures, and the page's own words.

## Acceptance Test

`tests/unit/test_one_saving_per_element.py`: no sentence of a report states a saving without "up to". Mutation: one of them back to "saves".
