# UX-2908: a uniform slowdown makes `compare` name a blast step on noise

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-2905 | **Found by:** round 265's verifier, 2026-12-23 | **Serves:** R1, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3777; the guard is that row's

## Motivation

On a uniform slowdown with no local regression (every duration x1.3), `compare`'s regressed verdict still prints
"lib-f.bst grew the most beyond the median ratio" as its Next step. The residual behind it is +0.05 s, inside the
noise band `compare` itself uses, so the step sends a reader to `bga blast` for an element that did not grow.

## Decomposition

surfaces: `compare_steps` in `bga/next_steps.py`, which picks the largest residual; the noise band `compare` computes
for its verdict
inputs: a run pair with every duration x1.3, and a run pair where one element grows 4 s beyond the median
journey: a reader runs `bga compare` after a machine-wide slowdown and follows the printed step
gap: the step ranks by the largest residual without asking whether that residual is above the noise band

## Required Fix

No blast step when the largest residual is inside the noise band `compare` uses for its verdict. The regressed verdict
then prints the step its other branch prints, not a blast on noise.

## Out of Scope

The verdict's own thresholds, and the noise band's width.

## Acceptance Test

On the uniform x1.3 pair, the Next block names no `bga blast` for `lib-f.bst`; on the pair with a 4 s grower, it still
names `bga blast` for that element. A guard reddens when the noise-band check is removed.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3777`](UX-3777-a-comparison-tells-noise-a-cache-hit-or-an-unmeasured-part-as-a-result.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
