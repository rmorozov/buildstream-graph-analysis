# UX-2851: a build that built nothing is the next build's baseline and reads as a failed hook

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R1, R3 | **Topic:** capture | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

After a 2 s build with everything cached, the next real one is compared with it: "DIFFERENT WORK +9666.8%, 1.99 s →
194.36 s". Its changed list leads with elements of 0 to 1 s ("all.bst: appeared (0.00s)") and leaves out the 65 s
ones.

The cached run's own report says that Plane 2 recorded no process because of its flags or "a hook that failed to
attach". It never says that nothing was built, which the scheduler log holds, and its headline is "Neither the chain
nor the scheduler can be named".

## Decomposition

surfaces: the `@prev` choice in the snapshot's store, `bga/plane2.py`'s empty message, the headline, `compare`'s changed list
inputs: nothing built, one element built, a failed first element, a hook that really failed
journey: rebuild after a change
gap: the commonest build in a working day breaks the next one's comparison

## Required Fix

The snapshot compares with the last run that built something and names the one it skipped. A run with no build span
says "everything was cached". The changed list is ordered by time.

## Out of Scope

Pruning cached runs from the store.

## Acceptance Test

Build, build again, change one element, build: the third report's baseline is the first run. The cached run's report
does not mention the hook, and a run with build spans and no processes still does. Restoring the plain previous run
reddens it.
