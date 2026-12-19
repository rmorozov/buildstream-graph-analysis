# UX-2285: the payload charges seconds through a measured contention curve, inside its observed range only

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2271, UX-2272, UX-2284 | **Found by:** Ruslan, 2026-12-18 (the scenario lab thread: "can't we derive something from knowing real traced durations and resource consumption profiles made by bga hook", then "yes, let’s file these rows these as well") | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The scenario lab charges fixed virtual seconds, so it models no contention (UX-2270). With UX-2284's curve the meter can charge seconds x inflation(u) at the current virtual load, a contention replay labelled with its host class.

## Decomposition

surfaces: tools/vcpu/accountant.py (cost at charge time), the lab plan, the modelled labelling
guards: none yet; the architect names them
gap: contention is not measured on real captures, or not carried into the lab
track: an architect shapes it after UX-2271, UX-2272, UX-2284

## Required Fix

The accountant takes an optional `--curve` file; at each charge it multiplies the declared seconds by the tool class's inflation at the current virtual load, and adds the curve's run-queue wait as non-CPU wall. A load outside the curve's observed range ends the run with `curve out of range` naming the range, never a clamp. Every file the run writes names the curve's host class beside `modelled`.

## Out of Scope

Extrapolating a curve past the loads or host class it was measured on; speed claims at scales never run.

## Acceptance Test

With a curve of 1.3 at u 4, a 10 s cc1 charged at virtual load 4 ends at 13 s; at load 8 with a curve observed to 4 the run stops naming the range; without --curve the costs are UX-2271's unchanged; the guard goes red under the Decision's mutation.
