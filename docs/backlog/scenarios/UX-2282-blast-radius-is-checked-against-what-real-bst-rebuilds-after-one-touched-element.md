# UX-2282: blast radius is checked against what real bst rebuilds after one touched element

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2275 | **Found by:** Ruslan, 2026-12-18 (the scenario lab thread: "can this also be handy in our what-if analysis scenarios?", then "yes, let's file new rows") | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The scenario lab (UX-2270) runs real tools with fake work at N virtual cores. Here it serves what-if analysis:
`bga blast` (`bga/blast.py`) says what rebuilds if an element, path or url is touched. The lab can touch one element of a generated project, rebuild with real bst, and read what bst actually rebuilt, so bga's blast set is checked against BuildStream's own cache keys.

## Decomposition

surfaces: tools/vcpu/lab.py (a touch-and-rebuild step), bga/blast.py (read only)
guards: none yet; the architect names them
gap: no check of this what-if against a run of the real tools
track: an architect shapes it after UX-2275 lands

## Required Fix

Per touched element, bga's blast set beside bst's rebuilt set, any difference named in both directions. The architect's Decision names the files, the guard, the mutation and the bound.

## Out of Scope

Speed claims and calibration to a real host (UX-2270); contention, which fake work cannot model.

## Acceptance Test

On a `layered` topology, touching one mid-layer element gives a rebuilt set equal to `bga blast`'s closure; the guard goes red under the Decision's mutation.
