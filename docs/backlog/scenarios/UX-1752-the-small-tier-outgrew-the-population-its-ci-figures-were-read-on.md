# UX-1752: the small tier outgrew the population its CI figures were read on, and its slowest step is 86% of the backstop

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 200's push-check after the catch-up onto main `bc0a6583`, 2026-12-05 | **Serves:** every push to main | **Topic:** guards | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_tiers_are_a_partition.py`

## Motivation

`test_the_backstops_were_sized_on_this_tree` is a staleness tripwire at 1.5x `SMALL_TIER_POPULATION_FILES` (473 at
`e88c2773`, ceiling 709.5). Main `bc0a6583` holds 707 small-tier files; round 200's nine guards make 716.

```text
$ python3 -m pytest -q -p no:cacheprovider tests/unit/test_the_tiers_are_a_partition.py   # 5d4d7d275
E   AssertionError: the small tier is 716 files against the 473 the backstops were sized on. ...
```

Re-read off the newest main run with all four interpreters, run 47488717630 (`3ca511e71`, 691 small files),
step `Test (small tier, single process)` (push only): 3.11 919s, 3.12 897s, 3.13 1017s, 3.14 1036s. The
step's `timeout 1200` is 1.16x the slowest, where `test_each_backstop_is_far_above_normal_running` asks for 3x:
the next main push that adds ~100 s of small tests is killed with no failure named.

## Decomposition

surfaces: `tests/tiers.py` (`SMALL_TIER_CI_SLOW_1P_S`, `SMALL_TIER_CI_FAST_1P_S`, `SMALL_TIER_POPULATION_FILES`,
`SMALL_TIER_BACKSTOP_1P_S`), `.github/workflows/ci.yml` (the step's `timeout`)
guards: `tests/unit/test_the_tiers_are_a_partition.py`
gap: none - the tripwire fired as designed
track: mechanical

## Required Fix

The four figures re-read off run 47488717630, the population set to its 691 files, and the backstop moved to at
least 3x the slowest in both places.

## Out of Scope

Why the single-process tier tripled in seconds since round 152 (333s on 473 files, 1036s on 691): a second row if
it matters; the tripwire asks only for the figures.

## Acceptance Test

`test_the_tiers_are_a_partition.py` passes on 716 files, and each of the backstop's two copies alone at 1200 reddens it.

## Outcome (round 200, 2026-12-05) — 🟢 Done

**Premise:** held.

### The gap, measured

The Motivation's run: 716 small files against a 709.5 ceiling; backstop 1200 against a 3x floor of 3108.

### After

```text
$ python3 -m pytest -q -p no:cacheprovider tests/unit/test_the_tiers_are_a_partition.py
17 passed
```

`SMALL_TIER_CI_SLOW_1P_S` 333 -> 1036 (3.14), `_FAST_1P_S` 202 -> 897 (3.12), `SMALL_TIER_POPULATION_FILES`
473 -> 691 (ceiling 1036.5), `SMALL_TIER_BACKSTOP_1P_S` and the step's `timeout` 1200 -> 3600 (3.5x).

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| M1 | `ci.yml`'s `timeout 1200`, `tiers.py` at 3600 | 1 of 17 |
| M2 | both at 1200 | 1 of 17 |

### Deviation from the Required Fix

None.
