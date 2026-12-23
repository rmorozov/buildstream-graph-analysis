# UX-2846: an ordinary build that fills its CPUs reports four violations

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R1, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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
