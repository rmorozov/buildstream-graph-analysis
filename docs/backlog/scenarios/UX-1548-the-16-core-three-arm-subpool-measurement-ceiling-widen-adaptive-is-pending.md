# UX-1548: the 16-core three-arm subpool measurement (ceiling, widen, adaptive) is pending

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1543` | **Found by:** the round-184 `UX-1543` track | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — the measurement's table is the record; `subpool_measure.py`'s 22 mutations (`UX-1543`) guard its arms

## Motivation

On the 4-core host the three arms ran, and the two that widen the subpool peaked at 16 workers:

```text
4 cores   widen and adaptive: peak 16, memory 1262 MiB   ceiling: 320 MiB
          no measurable core gain
```

That is the 4-core record only. The 16-core run of the same three arms is what decides the subpool's width, and it has
not run.

## Decomposition

surfaces: `subpool_measure.py` on a 16-core host
guards: the three arms' peak, memory and wall, from one run
gap: no 16-core reading for ceiling, widen or adaptive
track: judgement

## Required Fix

Run the three arms on a 16-core host with `subpool_measure.py` and paste the table: peak, memory, wall, per arm.

## Out of Scope

The 4-core result; the adaptive default, which is the owner's call.

## Acceptance Test

The 16-core table is pasted with the command and host, and each arm names its peak against the ceiling. No mutation: a
measurement has no guard beyond its own arms.

## Outcome
