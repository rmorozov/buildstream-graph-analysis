# UX-1578: an expensive element's upstream exposure is ranked, cost times the building elements that can trigger it

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R1, R2, R5 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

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

## Decision

```text
Route:     new bga/exposure.py ranks measured elements by own duration x upstream building elements
           (`compute_reachability` closure, `sources.split_by_kind`, stacks not triggers); the analyzer publishes
           `signals.upstream_exposure` (top 3); a Key Finding prints it when a measured element has building upstream;
           `blast.answer` publishes `upstream_building_count` and the text prints it beside "Rebuilds"
Rejected:  re-ranking fan-in-ranking (UX-478 reads no durations by design); counting stacks
Files:     bga/exposure.py (new); bga/analyzer.py; bga/findings.py (~2203); bga/provenance.py; bga/schemas.py;
           bga/blast.py (`answer` ~455, `format_blast_text` ~709); goldens regenerated;
           tests/unit/test_an_expensive_elements_upstream_exposure_is_ranked.py
Guard:     that file - 10 s with 20 upstream ranks below 1,000 s with 5; a stack is not counted; blast prints the count
Mutation:  rank by upstream count alone - reds
Class:     product
Invariant: none
Split:     track D
Question:  none
```
