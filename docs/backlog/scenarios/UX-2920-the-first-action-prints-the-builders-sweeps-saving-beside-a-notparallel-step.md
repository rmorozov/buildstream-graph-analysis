# UX-2920: the first action prints the builders sweep's saving beside a `notparallel` step

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the `bga view` design review, round 266, 2026-12-23 (`/mnt/project-files/view-ui-review/round-266/`) | **Serves:** R1, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

On page N the first action reads "Remove `notparallel` from m165.bst or raise its job count before raising anything",
"replays 60.1 s shorter". `m165.bst` built for 2.0 s of a 330 s run. All 42 pinned elements together built for 37 s of
the 1,312 s of build time. The 60.1 s is the builders sweep's saving, 328.25 s less LB_cpu 268.1 s: `_builders_actions`
(`bga/findings.py`) takes its sentence from the capacity finding's step and its figure from
`sweep_curve.replayed_delta_us`. `UX-2842` capped the figure and left it on the wrong sentence.

F, L, D: freedesktop-sdk captures 50603910266, 47211049173, 46757126385; S: `bga gen-synthetic --store --seed 1 --layers 40
--width 60 --workload binaries`; N: the 300-element project, 4 builders x 4 jobs on 4 cores. Page code: PR 470 at `8eaa1ca87`.

## Decomposition

surfaces: `bga/findings.py`'s `_builders_actions`, the page's hero, the text report's first action
inputs: a run with pinned elements, one without, one where the sweep saves nothing
journey: what do I fix first
gap: a step and a price from two different fixes are printed as one

## Required Fix

A figure is printed only beside the change it was replayed for. A `notparallel` step is priced on the pinned elements,
or carries no price, and it leads only when it is worth more than the next row.

## Out of Scope

Modelling how much faster an element runs at a wider job count.

## Acceptance Test

On a planted core-bound run with one 2 s pinned element, no action naming it prints more than its own build time;
pairing the sweep's figure with that step again reddens it.
