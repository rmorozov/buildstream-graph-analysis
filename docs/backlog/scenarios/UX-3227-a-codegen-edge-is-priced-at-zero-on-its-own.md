# UX-3227: a codegen edge drop is priced at zero on its own

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`whatif` with the codegen edges alone says `28.0 s -> 28.0 s`; the only hint is a horizon line, `codegen.bst (build
18.0 s after it, pays off after the step before)`. Together with the chain the same edges matter, but no output says
which other change unlocks them, so the reader cannot tell a useless edit from one that pays later (stall, step 13).

## Decomposition

surfaces: the whatif horizon line and its text
inputs: an edge drop that pays alone, one that pays only with another, one that never pays
journey: R1 prices each fix separately
gap: a zero with a coded hint

## Required Fix

When a drop saves nothing alone but does with another selected or proposed change, whatif names that change and the joint saving.

## Out of Scope

Searching all combinations.

## Acceptance Test

On the macro_micro fixture, whatif on the codegen edges alone names the chain as what unlocks them, with the joint saving; removing the line reddens it.
