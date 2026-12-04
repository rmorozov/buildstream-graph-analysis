# UX-1579: compare's verdict across host classes is the total against the median element ratio

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`bga compare` C (`783dba2b-cold-b4j4-45353008659`, EPYC 7763) vs `captures/fdsdk/615ab47f-cold-b4j4-46757126385` (D: 126 elements, Xeon 8573C 4/2 cores): total ×0.881, median element ×0.875, so nothing moved beyond host speed; the verdict reads "IMPROVED -11.9%" with the cross-host caveat underneath.

Write-up: project folder `outsider-walk-2026-12-04/outsider-walk-round4.md`.

## Decomposition

Surface: `bga/compare.py` verdict. Input classes: same host class; different class with uniform drift; different class with an outlier.

## Required Fix

When the host classes differ, the verdict compares the total ratio against the median ratio and says "no change beyond host speed" inside the band.

## Out of Scope

Noise bands.

## Acceptance Test

C vs D reads no change beyond host speed; a fixture with one outlier element reads changed; a mutation using the raw total reddens it.
