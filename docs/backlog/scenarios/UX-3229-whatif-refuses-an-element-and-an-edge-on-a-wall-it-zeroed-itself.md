# UX-3229: `whatif` refuses an element's CPU against a wall it zeroed itself

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`whatif --element core.bst --drop-edge ...` prints two separate results and `Plane 2
cpu_time.per_element['core.bst'].cpu_us is 9591613, more than its 0 ms wall on 4 cores can hold`. Core's wall was
10.0 s in the run; the 0 ms looks like the one `--element` sets, so the plausibility check would be judging the
projection, not the capture (cause to confirm). The message also shows an internal JSON path. The walk could not
price its fixes together (command 17).

## Decomposition

surfaces: `_cpu_plausibility_refusal` in `bga/edge_whatif.py`, the combined `--element` + `--drop-edge` text
inputs: element alone, edge alone, both; a capture whose CPU really is impossible
journey: R1 prices two fixes as one change
gap: a valid capture is called impossible

## Required Fix

The check reads the run's own walls; the combined selection gives one joint result; the refusal names the element in
words, not by its JSON path.

## Out of Scope

The refusal of a capture whose CPU is impossible.

## Acceptance Test

On the macro_micro fixture with Plane 2, core and an edge together project without a refusal, and the text gives one
joint saving; a planted impossible `cpu_us` is still refused. Each mutation reddens its case.
