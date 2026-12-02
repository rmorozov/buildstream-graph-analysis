# UX-1530: an element's second sandbox is never drained, because `_exit_once` accepts one `.done` per element

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1510` | **Found by:** the round-182 UX-1510 review-fix harness | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the harness pin lands with the UX-1510 merge

## Motivation

`_exit_once` accepts one `.done` per element, so a second sandbox for the same element is never drained. This is a
defect only if BuildStream runs two sandboxes for one element, which is unestablished.

## Decomposition

surfaces: `_exit_once` in the jobserver package
guards: none yet; the first step is a measurement
gap: whether BuildStream starts a second sandbox for one element is not known
track: judgement; the architect decides after the measurement

## Required Fix

First establish from a real build log whether an element ever gets two sandboxes. If it does, key `_exit_once` by
sandbox, not element. If not, record the measurement and close without a code change.

## Out of Scope

Anything else in the exit path.

## Acceptance Test

The measurement is pasted (the build log's sandbox count per element). If two sandboxes occur, a second `.done` is
drained. Mutation: key by element again (red).

## Decision

None yet; the architect shapes the row when it is picked.
