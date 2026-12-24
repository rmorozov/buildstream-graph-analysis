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

**Corrected in the round, 2026-12-24** (the first pair still read IMPROVED: tied ratios leave the MAD at 0.012):

- **Rounding:** spread = hypot(1.4826 x MAD, median q), q = 1 s / sqrt(12) x sqrt(c + r^2 b) / baseline, where `b` and `c` are 1
  when that side's time is whole seconds: at most 50 ms above one. Captures read 6.006 s and 14.018 s, never exact.
- **Gate:** unchanged from before this row: with the switch, the median where the group moved one way, else the total alone
  (`gate_ratio`). The gate never reads the range.
- **What could hide:** a withheld verdict says, in one line, the size of change the range hides. It names
  `--discount-shift=never`, not more baseline runs alone: they do not narrow the group's range.
- The compare chapter's `BAND` (`bga/viewer/chapters.js`) gets its `host_speed` entry.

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
093033Z  NO CHANGE BEYOND HOST SPEED  median x1.167, uncertain from x1.066 to x1.268; a change under about 10% would not show
093057Z  NO CHANGE BEYOND HOST SPEED  median x1.100, uncertain from x0.704 to x1.496; a change under about 37% would not show
```

Cells: 7 control groups x 4 switch values x band x host, 112, on whole-second and on half-second fixtures, against
`ddce7e31f`: verdict, text, JSON, comment and rule sentence agree in every one, and no gate exit differs.

Simulation, times N x 1.001 s, 4000 trials, 2 re-keyed elements, x1.0 machine; % at `ddce7e31f` -> MAD alone -> now:

```text
elements, noise            n    false verdict        missed +10%          missed +20%
5-15 s, 3%                 5    74.6->57.5->0.1      0.0->17.8->38.3      0.0->9.4->12.0
5-15 s, 3%                 8    53.8->38.9->0.0      0.0->10.3->21.1      0.0->0.5->0.8
5-15 s, 3%                30    29.6->28.0->0.0      0.0->0.3->0.5        0.0->0.0->0.0
5-15 s, 3% + 3/8 x0.8/1.25 8    86.2->6.7->1.9      11.4->84.0->87.9      0.3->59.4->61.9
60-180 s, 3%               8    47.8->0.4->0.4       0.0->6.8->6.8        0.0->0.0->0.0
```

A +20% change at 3% noise, 100,000 trials: missed 0.94% (5-15 s, n=8), 0.04% (n=12), 0.001% (60-180 s, n=8), 0 at n=30.

Mutation (guard: 40 tests; `BAND` in `test_the_compare_chapter_leads_with_the_delta.py`):

| mutation | result |
|---|---|
| rounding dropped | 2 failed |
| every side counted as whole seconds | 7 failed |
| no 50 ms slack | 1 failed |
| the baseline's rounding not scaled by the ratio | 3 failed |
| uncertainty set to 0 | 23 failed |
| noisy group dropped again as `no-shared-shift` | 14 failed |
| the gate reads the switch that was not passed | 1 failed |
| the gate takes the median of a noisy group | 2 failed |
| the gate reads the range | 2 failed |
| the noisy gate line dropped / the range note dropped | 2 / 1 failed |
| the hidden-change line dropped / its threshold dropped | 2 / 1 failed |
| the two ends not compared | 11 failed |
| the `host_speed` entry of `BAND` removed | 1 failed |

Deviation:

- On elements of 5-15 s a change of 10% is missed at n=8 one time in five (x1.0 machine) to one in two (x1.1), and on a
  few seconds more often: the price of whole seconds. A verdict the range withholds says the size in its second line.
- `UX-2850`'s fixtures moved from whole to half seconds: on 2-13 s whole seconds no 5% shift can be read.
