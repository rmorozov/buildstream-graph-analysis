# UX-1401: `analyze` proposes the edge whose removal prunes the chain

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-1398 | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R3 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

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

## Decision

```text
Route:     candidates are build edges whose removal shrinks the target closure (graph-only); each gets UX-1398's
           removed-only replay; the top three with removed work over 2% of baseline become a `pruning-edge` finding,
           priced, with its `bga whatif --drop-edge` command; reorder-only edges never reach the replay (empty pruned set)
Measured:  cap783: closure pass 0.07 s over 661 build edges, 37 candidates, replays 0.1 s; over 2%: doxygen->libxml2
           20.1%, cmake-stage1->buildsystem-cmake 6.4%; next bison->doxygen 1.3%
Rejected:  every edge into a CP element by total saving (admits openssl-class reorders); rank by moved bound (needs
           Plane 2, ~0 on a saturated host); CP-only (needless at 0.1 s)
Files:     bga/edge_whatif.py (`proposals()`), bga/analyzer.py, bga/findings.py (finding + READERS row ~118),
           bga/provenance.py (~231, ~930), bga/schemas.py if declared, tests/unit/test_analyze_proposes_the_edge_that_prunes_the_chain.py
Guard:     a pruning edge over 2%, a reorder-only edge with replay saving over 2%, a pruning edge under 2%: only the first
           is listed, with its command
Mutation:  drop the closure filter (reorder edge appears); threshold 0 (under-2% edge appears)
Class:     product
Split:     one track, after UX-1398
Question:  none
```

## Outcome
