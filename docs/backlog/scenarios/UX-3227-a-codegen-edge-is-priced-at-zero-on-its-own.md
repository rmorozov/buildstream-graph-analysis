# UX-3227: a codegen edge drop is priced at zero on its own

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`whatif` with the codegen edges alone says `28.0 s -> 28.0 s`; the only hint is `analyze`'s horizon line, `codegen.bst (build
18.0 s after it, pays off after the step before)`. The same edges are worth 3 s once core.bst is fixed, but no output says
which other change unlocks them, so the reader cannot tell a useless edit from one that pays later (stall, step 13).

## Decomposition

surfaces: the whatif horizon line and its text
inputs: an edge drop that pays alone, one that pays only with another, one that never pays
journey: R1 prices each fix separately
gap: a zero with a coded hint

## Required Fix

When a drop saves nothing alone but does with another selected or proposed change, whatif names that change and the joint saving.

## Decision

Files: bga/edge_whatif.py, bga/schemas.py, tests/unit/test_a_zero_edge_drop_names_what_unlocks_it.py
Guard: `tests/unit/test_a_zero_edge_drop_names_what_unlocks_it.py`
Mutation: drop the line; probe a library instead of the longest element
Model: sonnet, high

- **Cause:** confirmed for the zero. `edge_whatif.render` says nothing when `saving_us == 0`.
- **Route:** only when the saving is 0, one probe. Take the longest critical-path element not already selected (`findings.heaviest_on_path`) and call the existing `project` with it fixed. The data and function are already there; it is one candidate and no search.
  - It pays: `  Alone this saves nothing: core.bst (10.0 s) holds the finish. With core.bst instant too, the same drop takes the build from 21.0 s to 18.0 s, 3.0 s less.`
  - It does not: `  Alone this saves nothing, and nothing more with core.bst, the longest element on the critical path, made instant.`
- **Rejected:** naming the chain, which measures 0 s extra.
- **Files:** `bga/edge_whatif.py` (`answer`, `render`), `bga/schemas.py`. Size ~30.
- **Schema:** additive `edges.projected.unlocked_by` = `{element, before_us, after_us}`, only when the saving is 0.
- **Guard:** `tests/unit/test_a_zero_edge_drop_names_what_unlocks_it.py`. On the fixture, the six codegen edges name core.bst, 31.15 -> 24.15 s.
- **Mutations:** drop the line; probe a library instead of the longest element.
- **Inputs:** pays alone (no line); pays with another; never pays; the longest is already selected (take the next).
- **Correct in the row:** Motivation, Required Fix and Acceptance Test, "the chain" -> "core.bst".

## Out of Scope

Searching all combinations.

## Acceptance Test

On the macro_micro fixture, whatif on the codegen edges alone names core.bst as what unlocks them, with both durations; removing the line reddens it.
