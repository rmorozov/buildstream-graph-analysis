# UX-1578: an expensive element's upstream exposure is ranked, cost times the building elements that can trigger it

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R1, R2, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

On `captures/fdsdk/5ec57a69-incremental-b4j4-47211049173` (L: target spirv-llvm-translator, cut llvm, EPYC 9V74 4/2 cores), `bga blast components/llvm.bst` says "Rebuilds 2 elements"; the review-build cost runs the other way: llvm takes 103 upstream elements, 80 that build, each a trigger for 2.3 h on this host. "Elements that pull in the most" ranks by count, unweighted by the puller's own duration, and the never-read check sets `public-stacks/runtime-minimal.bst` aside as aggregating, so which of the 80 llvm reads is unexamined.

Write-up: project folder `outsider-walk-2026-12-04/outsider-walk-round4.md`.

## Decomposition

Surfaces: Key Findings; `bga blast`. Input classes: incremental; cold; element behind a stack.

## Required Fix

Rank elements by own duration × upstream building elements and print the top three in Key Findings; `blast` names an element's upstream triggers count beside its downstream.

## Out of Scope

The transitive never-read check through stacks (a row of its own when this lands).

## Acceptance Test

On L llvm ranks first with 80 triggers × 2.3 h; a fixture where a short element has the widest closure ranks below a long one; a mutation to count-only reddens it.
