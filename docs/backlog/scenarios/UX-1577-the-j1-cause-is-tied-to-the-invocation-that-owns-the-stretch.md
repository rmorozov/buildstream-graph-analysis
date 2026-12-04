# UX-1577: the serial stretch's -j1 cause names the invocation that owns the stretch, not any -j1 in the element

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R2 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

On `captures/fdsdk/615ab47f-cold-b4j4-46757126385` (D: 126 elements, Xeon 8573C 4/2 cores), gcc-base's 3.7 min serial stretch is owned by `freedesktop-sdk-stripper`, `strip` and `objcopy`, yet ends "its make/ninja asked for -j1". `requested_jobs` 1 comes from `make -j1 DESTDIR=… install` (element log line 137); the compile ran at 6.5 mean work processes. Same on bootstrap/gcc.

Write-up: project folder `outsider-walk-2026-12-04/outsider-walk-round4.md`.

## Decomposition

Surfaces: tracer `requested_jobs`; `bga/correlate.py` `_serial_cause`. Input classes: -j1 make owning the stretch; -j1 install beside a stretch it does not own; no -j.

## Required Fix

The clause prints only when the stretch's owners descend from the -j1 invocation; otherwise the neutral wording.

## Out of Scope

Changing fdsdk's install.

## Acceptance Test

On D, gcc-base's line has no -j1 clause; UX-1358's make -j1 fixture keeps it; a mutation back to element-wide reddens one.

## Decision

```text
Route:     `_PerElementParallelism` keeps each make/ninja -jN invocation's intervals, absorbed across shards;
           `_serial_fields` publishes `serial_wall_under_jobs_one_s` (serial stretch covered by a live -j1 invocation,
           via `_covered`); `_serial_cause` prints the -j1 clause only when that is >= half the serial wall; a report
           without the field reads the neutral wording
Rejected:  element-wide `requested_jobs` (the bug); parsing `serial_owners` (capped at 3, ranked by alive time);
           ppid ancestry (parent maps live only per shard)
Files:     tools/bst_native_build_tracer.py (`_PerElementParallelism` ~5855-5935, `_serial_fields` ~5610);
           bga/correlate.py (`_serial_stretch_view` ~437, `_serial_cause` ~1093); bga/schemas.py;
           tests/unit/test_a_serial_stretch_is_measured_not_averaged.py
Guard:     that file - `make -j1 install` ending before a stripper stretch gives no clause; UX-1358's make -j1 fixture
           keeps it; an old report reads neutral
Mutation:  `_serial_cause` reading `requested_jobs == 1` again - the install fixture reds
Class:     product
Invariant: one shard's -j intervals = N shards'; the seeded walk gains make -j1/-j4 lines; breaker due
Split:     track A1 with UX-1571
Question:  none
```
