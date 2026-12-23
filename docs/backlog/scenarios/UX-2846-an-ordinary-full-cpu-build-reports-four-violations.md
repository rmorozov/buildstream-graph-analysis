# UX-2846: an ordinary build that fills its CPUs reports four violations

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R1, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_page_checks_its_verdicts_agree.py`

## Motivation

Run N: 300 generated C++ elements, 4 builders x 4 jobs on 4 cores, cold, prints four "verdicts disagree" lines under
Violations: `oversubscription_vs_capacity_verdict`, `binding_constraint_vs_cpu_floor`,
`capacity_bound_vs_recommendation` and `capacity_bound_vs_capacity_verdict`. The 2,402-element synthetic run and the
incremental run print one each. Nothing is wrong with the captures.

The first has a cause: the peak of 13 counted as CPU tasks includes 9 fetches. The others are `UX-1268`'s pair and its
neighbours again, on a run where the cores and not the builders bind.

## Decomposition

surfaces: `bga/consistency.py`'s pairs and the four verdicts they compare
inputs: a run bound by cores, by builders, by its chain; fetches overlapping builds
journey: the first report a new owner reads; extends `UX-1268`
gap: a reader told of four violations distrusts a sound report, and a real one would sit beside them

## Required Fix

The verdicts take one binding resource, and only tasks on the PROCESS resource count as CPU tasks. A pair that is not
a contradiction leaves the list.

## Out of Scope

The checks on trace integrity.

## Acceptance Test

A capacity-bound run with fetches overlapping its builds reports no violation; counting the fetches reddens it, and a
planted true disagreement is still listed.

## Outcome (round 264, 2026-12-23)

Only tasks on the PROCESS resource count in `max_observed_concurrency`. `binding_constraint_vs_cpu_floor` leaves the
list: the capacity recommendation caps builders and the CPU floor bounds the wall, so both can hold. A capacity-bound
run contradicts "keep the builders" only where the graph allows no more, and contradicts a matched capacity verdict only
where more builders are advised, which replaces `UX-1268`'s reading of the 2,402-element page.

`python3 -m bga.cli analyze RUN -f json`, the `verdict_disagreement` pairs, before and after:

| run | before | after |
|---|---|---|
| N, cold: 300 generated C++ elements, 4 x 4 on 4 cores | 4, peak 13 | none, peak 4 |
| N, incremental | 1 | none |
| the 2,402-element synthetic run | 1 | none |

`python3 -m pytest -q -n0 tests/unit/test_the_page_checks_its_verdicts_agree.py` prints `17 passed`; under each mutation:

| mutation | output |
|---|---|
| fetches counted as CPU tasks again | 1 failed, 16 passed |
| a matched verdict contradicts at no change of builders | 4 failed, 13 passed |
| any constraint but the host's cores is "not a cap" | 2 failed, 15 passed |
