# UX-3581: a sandbox no log describes is named after the one element whose log was cut

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-3430`'s breaker, round 310, 2026-12-25, pre-existing | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`UX-1399` rules out each element whose whole log does not hold a sandbox's commands, and timing names the one left. A plugin that runs a sandbox with no
label leaves no block, so its whole log does not describe it. a.bst's second sandbox is such a one, and c.bst, building beside it, has a cut log:

```text
by_element         {"c.bst": 9, "a.bst": 3}      a.bst ran 7 of c.bst's 9
unused_candidates  a.bst: dep.bst                which that sandbox alone opened
```

`UX-3430`'s doubt takes the same rule: beside two cut logs such a sandbox stays nameless and withholds those two
elements alone.

## Decomposition

surfaces: the timing branch of `correlate_invocations` in `tools/bst_native_build_tracer.py`
inputs: commands no log holds beside one unsettled element, beside two, beside none; a log cut inside its block
journey: read an element's cost in a capture whose project has a plugin of its own
gap: a whole log is taken to describe every sandbox of its element
track: judgement

## Required Fix

Commands that no log holds are named by elimination only when the logs can be trusted to describe every sandbox. Measure on the real captures how many
names that rule gives today.

## Out of Scope

A sandbox with no commands digest at all.

## Acceptance Test

The capture above names the second sandbox after nobody. Naming it after c.bst reddens it.
