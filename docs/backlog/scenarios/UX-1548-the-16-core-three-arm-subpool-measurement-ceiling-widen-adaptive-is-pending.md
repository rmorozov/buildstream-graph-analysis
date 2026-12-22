# UX-1548: the 16-core three-arm subpool measurement (ceiling, widen, adaptive) is pending

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1543` | **Found by:** the round-184 `UX-1543` track | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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

## Outcome (round 240, 2026-12-22)

**Premise:** held. `python3 tests/subpool_measure.py arms` through `tools/owner_reading.py`, main `400aa292e`, Ryzen 9
5950X (16 cores, 32 threads, 124 GB), three repeats, medians; 16 jobs, `make -j4` under a pool of 16:

```text
arm        pool   peak  host cores  mem MiB  wall s
ceiling    idle      4        4.52      312     3.6
widen      idle     16       14.54     1231     1.3
adaptive   idle     16       14.36     1233     1.3
ceiling    busy      4        4.43      312     3.7
widen      busy      4        4.23      312     3.8
adaptive   busy      4        4.39      312     3.7
```

On an idle pool `adaptive`, the default, reads what `widen` reads: four times the ceiling's peak, 2.8 times faster, four
times the memory. On a busy pool all three hold the ceiling. The vault was whole after every arm (15/15, 3/3), 0 OOM kills.

**Mutation:** none new; the arms are guarded by `subpool_measure.py`'s 22 mutations (`UX-1543`).
