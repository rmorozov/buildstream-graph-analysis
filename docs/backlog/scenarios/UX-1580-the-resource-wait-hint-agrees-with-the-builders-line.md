# UX-1580: the resource-wait hint does not ask for more builders when the Builders line proposes fewer

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R5 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_capacity_aware_hints.py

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

## Outcome

Gap measured (`bga analyze D/run`, before):

```text
    -> builder slots, downloads or uploads were saturated — replay more builders with bga sweep to find the knee point
Builders: 3 with --jobserver off, max-jobs 4 - a small host: 4 cores, ...
```

Close measured (same command):

```text
    -> builder slots, downloads or uploads were saturated — builders x max-jobs = 16 already covers 4 cores; the Builders line proposes 3, so more builders is not the lever; bga sweep shows the shape of the curve either way
```

JSON `attribution_hints.resource_wait_us` carries the same sentence minus the step's sweep clause. The Builders line
(`result.builder_pool_recommendation`: `configured`, `builders`, `host_cpu_count`) is read as given, never re-derived.
Guard: 14 passed in 0.27s (5 new). With `--plane2` the wait-category step and the capacity step lead Plane 2's hint with the
same sentence (`_plane2_hint_after_proposal`), so text and JSON both name the proposal. 838 passed over the files naming resource wait or hints.

| Mutation | Reddened | Count |
|---|---|---|
| `_builders_already_cover` result ignored (`covered := None`) | test_a_proposal_of_fewer_builders_on_covered_cores... | 1 failed, 10 passed (before the end-to-end test) |
| json.py drops the pool argument | test_the_finding_and_the_json_hint_both_carry_the_proposal | 1 failed, 11 passed |
| findings.py `pool = None` | same | 1 failed, 11 passed |
| `and builders * jobs >= cores` dropped | test_builders_times_jobs_under_the_cores_keeps_the_advice | 1 failed, 13 passed |
| Plane 2 hint not led by the proposal | test_a_proposal_of_fewer_builders_leads_plane2s_hint_too | 1 failed, 13 passed |
