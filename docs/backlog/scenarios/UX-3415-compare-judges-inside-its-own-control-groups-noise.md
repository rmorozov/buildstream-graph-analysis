# UX-3415: `compare` judges a total that its own unchanged elements contradict

**Priority:** High | **Status:** 🔴 Not Started | **Found by:** the repeat outsider walk, 2026-12-24, main 5baf534a9, examples/06 renamed (/mnt/project-files/agent-skills-walk-2026-12-24-repeat/) | **Serves:** R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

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

- **Route:** with 5 or more same-key elements and the settings unchanged, the control group gives a range: its median ratio +/- 3 times the standard error of a median (1.2533 x 1.4826 x MAD / sqrt(n)), `DEFAULT_BAND_K` again.
- The total is judged at both ends of the range. Only when both ends give the same direction is it `improved` or `regressed`; else it is the existing `host_speed`, and the line prints the range the unchanged elements ran in.
- The gate still reads the total alone unless `--discount-shift` was passed (UX-2850). `never` and `other-host` are as before. `nothing-rekeyed` is UX-3416's.
- **Sweep:** simulate a machine factor plus per-element noise with and without a planted change; publish the false-verdict and missed-change shares before and after.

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
093033Z  IMPROVED   ... ran x1.053 to x1.200, median x1.167, which is uncertain from x1.143 to x1.190; total x1.127
093057Z  NO CHANGE BEYOND HOST SPEED  ... x0.895 to x1.333, median x1.100, uncertain from x0.715 to x1.485
```

**The first walk pair still reads IMPROVED.** The total is under the whole range: half of its ratios are x1.167 exactly,
so the MAD is 0.012. A 5 s planted change on a quiet machine reads `regressed` (guard).

Cells: 7 control groups x 4 switch values x band x host, 112 run before and after. Verdict, text, JSON, comment and rule
sentence agree in every one; `never`, `always`, other host, under 5, none re-keyed and settings moved or unknown are
unchanged; so is every gate exit without the switch.

Simulation (product code, 4000 trials, 2 re-keyed elements, x1.0 machine; %, before -> after):

```text
                       n    false      missed +5%   missed +10%  missed +20%   missed +30%
3% noise               5   55.6->2.8    1.0->65.9    0.0->19.8    0.0->0.3      0.0->0.0
                       8   50.0->0.3    0.2->65.2    0.0->6.8     0.0->0.0      0.0->0.0
                      30   21.0->0.0    0.0->11.7    0.0->0.0     0.0->0.0      0.0->0.0
3% + 3/8 at x0.8/1.25  8   88.0->3.8   28.0->93.1   10.7->84.3    0.3->57.6     0.0->34.1
10% noise              8   84.2->0.9   21.1->94.5    3.5->81.5    0.0->37.1     0.0->11.1
```

At 3% noise, 100,000 trials: a +20% change is missed 1 time at n=8, never at 12 or 30; +30% and -20% never.

Mutation (guard: 28 tests):

| mutation | result |
|---|---|
| uncertainty set to 0 | 18 failed |
| noisy group dropped again as `no-shared-shift` | 12 failed |
| the gate reads the range without the switch | 1 failed |
| the two ends not compared | 7 failed |
| the gate reads the median, not the slow end | 2 failed |
| the low end not clamped above 0 | 1 failed |
| `machine-still` by the median alone | 5 failed |
| the range's rule not named | 12 failed |

Deviation:

- Acceptance Test half met: pair `093033Z` still reads `improved` under the Decision's formula. Ranges that hold it
  (3 x scaled MAD without `/sqrt(n)`, the standard deviation for the MAD, or min..max) miss more; not taken.
- With `--discount-shift=proven` passed, the gate now reads the total against the range's slow end; on a noisy group it
  read the total alone before, so a regression it failed can pass.
- `machine-still` is now "both ends within 1% of x1.0"; a noisy group with a median of x1.0 is judged by its range.
