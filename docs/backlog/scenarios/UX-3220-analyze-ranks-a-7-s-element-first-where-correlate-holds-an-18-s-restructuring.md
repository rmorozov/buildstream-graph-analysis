# UX-3220: `analyze` ranks a 7 s element first where `correlate` holds an 18 s restructuring

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the agent-skills outsider walk, 2026-12-24, main afdd942fc, examples/06 (/mnt/project-files/agent-skills-walk-2026-12-24/) | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

On examples/06 with both planes, `analyze` (and `snapshot`) end in `core.bst is the first thing to fix, worth 7.0 s`
and their `Next:` block leads with core. `correlate` on the same run says `Replaying this run with those edges removed
... finishes in 10.0 s against 28.0 s: 18.0 s`. The larger saving is in a command the analyze output never names, so a
reader who stops at the report fixes the smaller thing first (walk stall, steps 6-8).

## Decomposition

surfaces: the analyze report's key findings and `compute_next_steps` in `bga/findings.py`
inputs: a two-plane run with a never-read restructuring; a run without Plane 2; a run with no restructuring
journey: R1 reads the report and fixes the first thing it names
gap: the restructuring's saving is only in `correlate`

## Required Fix

Where Plane 2 is present and `correlate`'s restructuring projects a larger saving than the first action, the report names it with its saving, or its `Next:` block leads with `correlate`.

## Out of Scope

Changing how the restructuring is computed (UX-3222).

## Acceptance Test

On the macro_micro fixture with Plane 2, the analyze text names the restructuring's saving or a `correlate` step before core; without Plane 2 the output is unchanged. Dropping the new line reddens it.
