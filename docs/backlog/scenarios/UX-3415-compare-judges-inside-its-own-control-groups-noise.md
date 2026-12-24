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
