# UX-2015: bga says when builders past the cores, under auto, starve the critical path

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Ruslan on the backlog overview thread, 2026-12-11 (decision D2 on `UX-2009`: warn now, design the grant order apart) | **Serves:** R5, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`UX-2009` measured examples/13 on CodSpeed x64 (8 usable CPUs, 3 repeats): `off32` 45.72 s, `auto32` 50.62 s
(+10.7%). The pool grants in arrival order, so 24 narrow jobs take tokens the giant on the critical path needs, and
its effective width falls from 7.2 to 5.1. Nothing bga prints tells a reader that the configuration itself is the
cause: the builders line sizes the recommendation, never judges the run's own builders against the cores under
`--jobserver auto`.

## Decomposition

surfaces: `compute_agent_sizing` and the builders note (`bga/correlate.py`), the text and JSON report
guards: a run with builders > usable CPUs under auto and a critical-path element below its declared width; the same
run under off; builders <= CPUs under auto
gap: the run's own builders are never read against its cores when a pool shares them
track: judgement — which evidence names the starvation (the critical element's effective width against its
declared one, or its token waits)

## Required Fix

When a run used `--jobserver auto` with more builders than usable CPUs, and an element on the critical path ran
below its declared width, `bga correlate` and `bga analyze` say so in one line: the builders, the CPUs, the
critical element's effective and declared width, and the builders the sizing rule would use. An instrument only:
nothing changes the pool (`UX-2016` is the intervention).

## Out of Scope

The pool's grant order, `UX-2016`. Off runs, where make's own pools contend without bga's.

## Acceptance Test

The `mixed` leg's `auto32` capture (run 47990286182) yields the line, and `off32` and an `auto` capture at 8
builders do not. Mutation: drop the critical-path condition, and the 8-builder capture reds.

## Outcome
