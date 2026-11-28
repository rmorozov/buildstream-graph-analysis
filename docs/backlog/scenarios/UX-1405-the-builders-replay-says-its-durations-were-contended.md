# UX-1405: the builders replay says when its durations were measured contended

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-1397 | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R5, R1 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

On `dd4b4ece-incremental-b4j4-41294887387` (EPYC 7763, builders 4, 0.99 h), the builders line replays builders 1 at 1.8 h. Measured
at builders 1 on the same host class (`783dba2b-incremental-b1j4-46138924901`): 1.04 h. The replay is 73% high because it replays
contended durations serially; four builders buy 5%, not the 45% the replay implies.

## Decomposition

Surfaces: `bga/cli.py` `_builder_pool_recommendation`, `bga sweep`. Depends on UX-1397's starved time per element.

## Required Fix

Where starved time is known, the replay at fewer builders uses each element's duration less its starved time, and the line says how
much of the run's task time was contended; without Plane 2 it says the replay assumes uncontended durations.

## Out of Scope

Modelling contention at more builders than measured.

## Acceptance Test

On the builders-4 capture above with its native report, the builders-1 replay reads within 15% of 1.04 h; a synthetic guard and a
mutation that ignores starved time reddens it.

## Outcome
