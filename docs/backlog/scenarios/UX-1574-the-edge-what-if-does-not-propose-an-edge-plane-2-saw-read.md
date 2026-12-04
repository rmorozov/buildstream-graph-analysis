# UX-1574: the pruning-edge proposal does not ask whether a consumer needs an edge Plane 2 saw it read

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R2, R1 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

On `captures/fdsdk/5ec57a69-incremental-b4j4-47211049173` (L: target spirv-llvm-translator, cut llvm, EPYC 9V74 4/2 cores), `analyze` prints "-97.9% of the replayed build is pulled in by one edge: components/llvm.bst → components/spirv-llvm-translator.bst", i.e. ask spirv-llvm-translator's author whether it needs LLVM. Plane 2's `declared_vs_used.unused_candidates` is empty: the edge was read. UX-1401 ranks edges by replay saving only.

Write-up: project folder `outsider-walk-2026-12-04/outsider-walk-round4.md`.

## Decomposition

Surface: UX-1401's proposal in `bga/report/text.py` / analysis. Input classes: edge read; edge never read; no Plane 2.

## Required Fix

With Plane 2 attached, an edge whose successor opened the predecessor's files is not proposed as a question; it may print as "read, so the saving needs the recipe to change". Without Plane 2 the current wording stays.

## Out of Scope

The replay itself.

## Acceptance Test

On L the llvm edge is not printed as a question; on D (no reads disproving it) the doxygen proposal stays; a mutation ignoring the reads reddens the guard.
