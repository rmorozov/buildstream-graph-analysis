# UX-1573: an element's compiler CPU is split by source subtree beside the split-candidate line

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

On `captures/fdsdk/5ec57a69-incremental-b4j4-47211049173` (L: target spirv-llvm-translator, cut llvm, EPYC 9V74 4/2 cores), `correlate`'s split-candidate line says llvm "runs 7.67 concurrent work processes inside one element" and leaves the split "a human decision". The tracer holds every `cc1plus` argv. By hand, TU counts from the ninja lines: llvm/lib 1,811 (41%), clang/lib 950 (22%), clang-tools-extra 640 (15%), llvm/tools 310, AMDGPU 166, lld 115 - the evidence a split needs, which bga never prints.

Write-up: project folder `outsider-walk-2026-12-04/outsider-walk-round4.md`.

## Decomposition

Surfaces: the tracer's per-element aggregation; `bga/correlate.py` split-candidate. Input classes: one source tree; several; generated sources under the build dir; no `-c` argument.

## Required Fix

Aggregate each element's compiler CPU by the `-c` source path, two levels under the source root, and print the top three subtrees with CPU-minutes on the split-candidate line.

## Out of Scope

Proposing the split; link and tablegen attribution.

## Acceptance Test

On L clang-tools-extra prints between 10% and 20% of llvm's compiler CPU; a fixture with two subtrees at 3:1 CPU prints 75%/25%; a mutation keying on the basename reddens it.
