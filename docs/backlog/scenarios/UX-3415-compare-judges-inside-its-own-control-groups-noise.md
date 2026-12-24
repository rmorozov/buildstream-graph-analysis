# UX-3415: `compare` judges a total that its own unchanged elements contradict

**Priority:** High | **Status:** 🟢 Done | **Found by:** the repeat outsider walk, 2026-12-24, main 5baf534a9, examples/06 renamed (/mnt/project-files/agent-skills-walk-2026-12-24-repeat/) | **Serves:** R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_verdict_is_beyond_its_control_groups_noise.py`

## Motivation

The same candidate project was built twice against one baseline (`out/20-*` of the walk). Eight of nine elements kept their cache key.

```text
IMPROVED   total +12.7%; same-key elements ran x1.167, "0.68s faster than that predicts"
REGRESSED  total +10.4%; same-key elements ran from x0.895 to x1.333
```

`_control` (`bga/shift.py`) takes the median of the same-key ratios as exact, and drops the group when it did not move one way. In both runs the
total sits inside what unchanged work did on its own.

## Decomposition

surfaces: `decide`, `_control` in `bga/shift.py`; the verdict branch in `bga/compare.py`; the verdict chain and text
inputs: a quiet control group, a noisy one, one that moved one way, fewer than 5, settings moved, a baseline band, each `--discount-shift`
journey: R1 repeats a build and asks whether the change helped
gap: one change reads as improved and as regressed

## Required Fix

A verdict claims a direction only where the total is beyond what the same-key elements show the machine did, with that figure's own uncertainty.

## Decision

Files: bga/shift.py, bga/compare.py, bga/schemas.py, docs/guides/cli.md, tests/unit/test_a_verdict_is_beyond_its_control_groups_noise.py
Guard: `tests/unit/test_a_verdict_is_beyond_its_control_groups_noise.py`
Mutation: the uncertainty set to 0; the noisy group dropped again as `no-shared-shift`; the gate reading it without the switch
Model: sonnet, high

- **Route:** with 5 or more same-key timed elements and the settings unchanged, the control group gives a range round
  `R = sum(candidate) / sum(baseline)`, weighted by time as the total is: R +/- 3 (`DEFAULT_BAND_K`) x hypot(scatter, rounding).
- scatter = sqrt(n/(n-1) x sum((c - R b)^2)) / sum(b). rounding = sqrt(sides / 12) s / sum(b), a side being a time at most
  50 ms above a whole second (1 for the candidate's, R^2 for the baseline's), and never more than |R - 1|.
- The total is judged at both ends. Only when both give one direction is it `improved` or `regressed`; else `host_speed`.
- The gate is as before this row: with the switch, the median of the ratios where the group moved one way, else the total
  alone (`gate_ratio`). It never reads R or the range.
- A withheld verdict says on one line what the unchanged elements and the build took, on a second the size of change the
  range hides; its `Why:` is under 300 characters.
- The compare chapter's `BAND` (`bga/viewer/chapters.js`) has a `host_speed` entry.

**Corrected in the round, 2026-12-24:** the first two estimators (median +/- MAD; the same with the median rounding added)
failed, the second hiding +24.8% on a machine that had not moved: the rounding of 1 s elements was applied to a 600 s total.

## Out of Scope

The fixed 1% rule with no control group. A new verdict kind.

## Acceptance Test

Both walk pairs read as no change beyond the machine; a planted change of 5 s on a quiet machine still reads as regressed; uncertainty 0 reddens it.

## Outcome

Gap measured, `bga compare` on the walk's stored runs, baseline `20261224T092944Z`, at `ddce7e31f`:

```text
093033Z  IMPROVED   same-key 8 of 9, x1.167; total x1.127 - 0.68s faster than that predicts
093057Z  REGRESSED  total +10.4%, judged alone (no-shared-shift; same-key x0.895 to x1.333)
```

Close measured, same commands:

```text
093033Z  NO CHANGE BEYOND HOST SPEED  x1.151 (6% to 24% longer), build 13% longer; under about 9% would not show
093057Z  NO CHANGE BEYOND HOST SPEED  x1.153 (5% shorter to 36% longer), build 10% longer; under about 19% would not show
```

The guard's generator (whole seconds, total = sum or longest of two chains, machine x0.85-1.15, 2% noise), 4000 trials;
% at `ddce7e31f` -> now. `tests/unit/test_the_range_holds_its_false_share_in_a_seeded_simulation.py` runs it at 400:

```text
elements     n   total  false direction   missed +10%     missed +25%
5-15 s       8   sum    84.1 -> 0.6       14.4 -> 16.3    0.0 -> 0.0
5-15 s       20  path   83.4 -> 0.1       10.7 ->  0.5    0.0 -> 0.0
60-180 s     8   path   59.9 -> 1.4        0.1 ->  0.1    0.0 -> 0.0
mixed        8   sum    91.0 -> 0.3       21.1 ->  2.0    0.0 -> 0.1
mixed        20  path   91.5 -> 1.9       23.7 -> 10.9    3.6 -> 5.8
11 s, alike  8   path   80.5 -> 6.5        2.8 ->  4.5    0.0 -> 0.0
```

Cells: 7 control groups x 4 switch values x band x host, 112, on whole-second and half-second fixtures, against `ddce7e31f`:
verdict, text, JSON, comment and rule sentence agree, and no gate exit differs.

Mutation (the three guards of this row and `UX-3416`, 78 cases; the last five with the `BAND` guard, 84):

| mutation | failed |
|---|---|
| rounding dropped / not capped / without the 50 ms slack | 7 / 4 / 3 |
| scatter dropped / without n/(n-1) / added linearly | 24 / 2 / 1 |
| the median of the ratios as the centre | 5 |
| the baseline's sides not scaled by R^2 | 4 |
| the gate follows the verdict's ratio | 7 |
| the held line not said / without its scatter words | 12 / 12 |
| the two directions of the percent words swapped | 1 |
| the stood-still line always quoting the median | 1 |
| the `Why:` grown past 300 characters | 1 |
| the gate line says the group "did not move one way" | 3 |
| the hidden-change size from the regression end only | 1 |
| the two ends not compared | 25 |
| the gate reads the switch that was not passed | 1 |
| the hidden-change line dropped / the range note dropped | 3 / 1 |
| the `host_speed` entry of `BAND` removed | 1 |

Deviation:

- `UX-2850`'s guard runs at two sizes: x10 (20-130 whole seconds) every original expectation holds; at 2-7 s ten cells now
  expect the withheld verdict, named in `WITHHELD`: whole seconds that short cannot settle 7-19% on a shifted machine.
- Elements all one size that read alike leave no rounding to allow for (the cap): at 3 s and 6 s, unchanged builds are
  given a direction in 11-75% of trials, from the rounding of what was re-keyed.

On the joined tree: with a baseline set, the size that "would not show" left out the runs' own observed range (14% named,
16.1% withheld), and the page's compare line did not say the range; both fixed, each guard reddened by its mutation.
