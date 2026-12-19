# UX-2281: the topology generator takes its graph and durations from a real capture

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2274 | **Found by:** Ruslan, 2026-12-18 (the scenario lab thread: "can this also be handy in our what-if analysis scenarios?", then "yes, let's file new rows") | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The scenario lab (UX-2270) runs real tools with fake work at N virtual cores. Here it serves what-if analysis:
the owner's what-if on a real project's shape: an element graph, each element's measured duration, its compile-unit count and link fan-in, read from a real capture, so "what if this project ran on 32 cores, on the patched arm, with DTLTO" runs through the real tools. The answer is a graph-plus-orchestration result like the replay's, never a wall-time promise.

## Decomposition

surfaces: tools/vcpu/topology.py (a `from-capture` family), bga's capture readers (read only)
guards: none yet; the architect names them
gap: no check of this what-if against a run of the real tools
track: an architect shapes it after UX-2274 lands

## Required Fix

A `from-capture` family whose name hashes the capture's graph and durations, the capture's identity in bga-topology.json, and the same modelled labelling as every lab file. The architect's Decision names the files, the guard, the mutation and the bound.

## Out of Scope

Speed claims and calibration to a real host (UX-2270); contention, which fake work cannot model.

## Acceptance Test

A capture of the 11-serial-giant example yields a project whose element graph and declared seconds match the capture's, element by element; the guard goes red under the Decision's mutation.
