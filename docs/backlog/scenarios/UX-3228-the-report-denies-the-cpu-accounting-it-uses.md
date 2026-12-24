# UX-3228: the report denies the CPU accounting it uses

**Priority:** Low | **Status:** 🔴 Not Started | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

One `analyze` text of a two-plane run prints `LB_cpu (CPU over cores): 10.6 s (... coverage 1.00)`, and 30 lines below
it `Dispatch Occupancy (no real CPU accounting in this run)` and `I9 needs real CPU accounting, absent here`
(walk raw `snapshot.txt` 575, 604, 606). The capture measured 42.23 s across 998 of 998 traced processes. The absent
thing is a measured core *capacity* (`effective_cpus_source == "measured"`), which the words do not say.

## Decomposition

surfaces: the occupancy heading and reconciliation line in `bga/report/text.py`
inputs: a two-plane run without measured capacity; a run with neither; a run with measured capacity
journey: R1 reads one report top to bottom
gap: one name for two different measurements

## Required Fix

The heading and the reconciliation line name what is missing (a measured CPU capacity), and do not deny Plane 2's CPU.

## Out of Scope

Reconciling I9 from Plane 2's CPU.

## Acceptance Test

On a two-plane run without measured capacity, no line says CPU accounting is absent while `LB_cpu` prints; restoring
the old words reddens it.
