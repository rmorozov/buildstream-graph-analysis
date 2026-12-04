# UX-1580: the resource-wait hint does not ask for more builders when the Builders line proposes fewer

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R5 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

On `captures/fdsdk/615ab47f-cold-b4j4-46757126385` (D: 126 elements, Xeon 8573C 4/2 cores), Key Findings says "builder slots, downloads or uploads were saturated — replay more builders with bga sweep" while the Builders line proposes 3 of 4, on 4 builders × max-jobs 4 = 16 jobs over 4 cores. UX-35's oversubscription check reads builders against cores only.

Write-up: project folder `outsider-walk-2026-12-04/outsider-walk-round4.md`.

## Decomposition

Surface: `bga/report/_shared.py` `resource_wait_advice`. Input classes: builders × max-jobs over cores; under.

## Required Fix

The oversubscription check uses builders × max-jobs against host cores, and the hint defers to the Builders line when it proposes fewer.

## Out of Scope

The sweep.

## Acceptance Test

On D the hint does not say more builders; a mutation back to builders-only reddens it.

## Decision

```text
Route:     `resource_wait_advice` also takes the run's decided Builders recommendation, used as given (UX-35/UX-17);
           when it proposes fewer builders than the run had and builders x max-jobs >= host cores, the hint says
           "builders x max-jobs = 16 already covers 4 cores; the Builders line proposes 3, so more builders is not the
           lever"; both findings.py sites and the JSON hints pass it
Rejected:  lowering UX-09's 8x oversubscription ceiling to 1x (contradicts UX-09's measured 4x16 row)
Files:     bga/report/_shared.py (~154-187); bga/findings.py (~1787-1795, ~3013-3016); bga/report/json.py (~379);
           tests/unit/test_capacity_aware_hints.py
Guard:     that file - builders 4, max-jobs 4, 4 cores, proposing 3: no "more builders", the Builders line named, text =
           JSON; a proposal at or above the current count keeps today's advice
Mutation:  drop the recommendation argument - reds
Class:     product
Invariant: none
Split:     track D
Question:  none
```
