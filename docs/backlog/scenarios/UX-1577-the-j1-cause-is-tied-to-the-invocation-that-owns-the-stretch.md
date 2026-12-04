# UX-1577: the serial stretch's -j1 cause names the invocation that owns the stretch, not any -j1 in the element

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R2 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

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
