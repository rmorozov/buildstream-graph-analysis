# UX-1574: the pruning-edge proposal does not ask whether a consumer needs an edge Plane 2 saw it read

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R2, R1 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_analyze_proposes_the_edge_that_prunes_the_chain.py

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

## Decision

```text
Route:     `_pruning_edge_findings` reads `plane2_report['declared_vs_used']`: an edge whose successor has a `used` row for
           the predecessor with `opened_files > 0` is read and leaves the question; the detail counts "N read edges set
           aside: the saving needs the recipe to change"; the headline asks about the top unread or row-less edge; all
           read prints no finding; no Plane 2 keeps the wording
Rejected:  classifying inside `edge_whatif.proposals` (runs before Plane 2 attaches); a stack in `aggregating_dependencies` as read
Files:     bga/findings.py (~484-540); bga/schemas.py (~2072, a `read` count); bga/provenance.py (~623, only if the
           evidence shape moves); tests/unit/test_analyze_proposes_the_edge_that_prunes_the_chain.py
Guard:     that file - a `used` row for the top edge gives no "Ask ... whether it needs"; `unused_candidates`, no row or no
           Plane 2 keep it; real data: `bga analyze L/run --plane2 L/native-report.json`
Mutation:  every edge treated as unknown - reds
Class:     product
Invariant: none
Split:     track D
Question:  none
```

## Outcome

Gap measured (`bga analyze L/run --plane2 L/native-report.json`, before):

```text
-97.9% of the replayed build is pulled in by one edge: components/llvm.bst → components/spirv-llvm-translator.bst
```

Close measured: on L the pruning-edge finding is gone (`used` row llvm/spirv has opened_files 302, no other
edge over the line); on D the proposal stays: `-20.6% ... one edge: components/doxygen.bst → components/libxml2.bst`.
Guard: 27 passed in 0.96s (8 new: read edge silent; unread, zero opens, another edge, no row keep it; no Plane 2;
one read among unread counted; three read do not hide an unread fourth; all read proposes nothing).
`edge_whatif.proposals` carries `ranked` (every priced row) when more than three are over the line, so the next unread
edge replaces a read one; edges never priced (bounded under the third row) stay unknown. `with_timeline` golden gains `read_edges: 0`.

| Mutation | Reddened | Count |
|---|---|---|
| `_read_edges` row filter `if False` (every edge unknown) | test_an_edge_the_successor_read_is_not_a_question | 1 failed, 23 passed |
| `set_aside = []` (read count dropped) | the mixed case, the fourth-edge case | 2 failed, 25 passed |
| `ranked` ignored (top three only) | test_three_read_edges_do_not_hide_an_unread_fourth | 1 failed, 26 passed |
