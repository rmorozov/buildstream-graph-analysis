# UX-1575: a two-element incremental rebuild does not read as a mesh of near-equal chains

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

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

## Decision

```text
Route:     the analyzer computes `zero_slack_share` over elements with a BUILD task in this run
           (`cache_effectiveness.built_elements`); `_zero_slack_off_path` filters the same set, so provenance's
           `_mesh_rule` follows unchanged; the order line's parenthetical becomes "build X after it"
Rejected:  filtering only in findings.py (published share and the claim would disagree); hiding the line on incremental
           runs (a wide incremental set can be a real mesh)
Files:     bga/analyzer.py (~1655); bga/findings.py (~1077-1100, ~1895-1913); bga/schemas.py;
           tests/unit/test_a_small_rebuild_set_does_not_read_as_a_mesh.py
Guard:     that file - two built elements in a chain plus ten cached zero-slack ones print no mesh-graph and an order line
           naming "build ... after"; the diamond fixture still reads two chains
Mutation:  count cached elements in the share or the off-path count - reds
Class:     product
Invariant: none
Split:     track D
Question:  none
```
