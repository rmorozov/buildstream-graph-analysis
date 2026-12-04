# UX-1575: a two-element incremental rebuild does not read as a mesh of near-equal chains

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

On `captures/fdsdk/5ec57a69-incremental-b4j4-47211049173` (L: target spirv-llvm-translator, cut llvm, EPYC 9V74 4/2 cores) (2 rebuilt, 159 cached), Key Findings says "61.5% of elements have zero slack, 95 off the critical path — a mesh of near-equal chains" and "In this order: components/llvm.bst (2.9 min) -> components/spirv-llvm-translator.bst (0 ms)", numbers no reader can place.

Write-up: project folder `outsider-walk-2026-12-04/outsider-walk-round4.md`.

## Decomposition

Surface: slack and ordering lines in Key Findings. Input classes: cold run; incremental with a 2-element rebuild set; incremental with a wide set.

## Required Fix

Slack, the mesh line and the ordering are computed over the elements this run built; the ordering's parenthetical is named.

## Out of Scope

Cold-run wording.

## Acceptance Test

On L the mesh line is absent and the order line names what its number is; a mutation counting cached elements reddens it.
