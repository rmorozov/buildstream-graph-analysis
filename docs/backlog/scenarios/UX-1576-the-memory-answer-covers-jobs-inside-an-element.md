# UX-1576: the memory answer counts the jobs inside an element and says why an envelope is missing

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R5, R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

On `captures/fdsdk/5ec57a69-incremental-b4j4-47211049173` (L: target spirv-llvm-translator, cut llvm, EPYC 9V74 4/2 cores), `correlate` says llvm's largest process peaked at 2388 MB "(the capture recorded no host memory, so this cannot do it for you)" while `run-context.json` holds `host_memory_mb 15983`: the envelope is skipped because builders 4 exceeds the 2 measured elements. And the envelope sums one process per builder, while llvm ran up to 8 work processes (`peak_work_concurrency`): at `-j16` its `cc1plus` peaks need ~38 GB.

Write-up: project folder `outsider-walk-2026-12-04/outsider-walk-round4.md`.

## Decomposition

Surface: `bga/correlate.py` `_memory_envelope` and the peak-memory row. Input classes: builders > measured elements; one dominant element; no host memory.

## Required Fix

The missing-envelope reason is stated truthfully; for an element over half the wall, print max-jobs (or peak work concurrency) × its per-process peak against host memory, beside UX-1572's projection.

## Out of Scope

Summing measured RSS over time.

## Acceptance Test

On L the row names fewer measured elements than builders, and the in-element line reads ~9.6 GB at -j4 of 15.6 GB; a mutation restoring the old message reddens it.
