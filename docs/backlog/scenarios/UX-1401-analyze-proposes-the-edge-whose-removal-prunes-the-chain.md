# UX-1401: `analyze` proposes the edge whose removal prunes the chain

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-1398 | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

On `783dba2b-cold-b4j4-45353008659`, `whatif --drop-edge components/doxygen.bst components/libxml2.bst` reads 3.99 → 3.19 h (−20.1%),
the largest single win, but `analyze` only lists libxml2 and doxygen as "pull in the most", unpriced. A reader who does not already
know the edge never types it.

## Decomposition

Surfaces: `bga/findings.py` (a new finding), the drop-edge replay. Input classes: a chain edge that prunes; one that only reorders;
no pruning edge.

## Required Fix

Replay each declared build edge into a critical-path element; print the top three that **prune** chain time over 2% as priced
questions to the recipe author, with the `bga whatif --drop-edge` command. Reorder-only edges are not proposed.

## Out of Scope

Explaining why an edge exists; runtime edges.

## Acceptance Test

`bga analyze` on `783dba2b-cold-b4j4-45353008659` prints the doxygen → libxml2 edge with −20 ± 1% and its command, and not
`openssl → python3`-class reorders; a synthetic guard, and a mutation that admits reorder-only edges reddens it.

## Outcome
