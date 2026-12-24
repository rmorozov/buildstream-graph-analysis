# UX-3222: `whatif` and `correlate` disagree on the same never-read edges

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

For the same 18 edges, `correlate` says `finishes in 10.0 s against 28.0 s`, while `whatif` with those 18 `--drop-edge`
says `28.0 s -> 2.0 s (-92.9%)`, `closure: 11 -> 3; pruned 8`: dropping the app's edges prunes the libraries out of
the build. Two commands give the reader two numbers for one change, and neither says why (stall, step 16).

## Decomposition

surfaces: the restructuring replay in correlate, the whatif closure in `bga/whatif`
inputs: edges into the target, edges among libraries, both
journey: R1 prices correlate's proposal with whatif
gap: two models, no statement of the difference

## Required Fix

`correlate`'s restructuring replay and `whatif --drop-edge` agree on the same edges, or whichever keeps the closure says so beside its number.

## Out of Scope

New edge evidence.

## Acceptance Test

On the macro_micro fixture, correlate's restructuring saving equals whatif's for its own edge list, or the text names the pruned elements. A mutation that restores the disagreement reddens it.
