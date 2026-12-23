# UX-2905: `compare` ends in a step chosen by its verdict

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2900 | **Found by:** the agent-skills design review, 2026-12-23 (thread "Design agent skills for bga"; audit on `567443f65`) | **Serves:** R1, R4 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`bga compare` ends at its verdict. What to do next differs by verdict and lives in docs prose.

## Decomposition

surfaces: the `compare` producer in `bga/next_steps.py`; its call site in `bga/cli.py`
inputs: the fixture runs named in UX-2900, in a store and outside one
journey: from the `compare` answer to the next question
gap: the answer ends without a command

## Required Fix

Regressed: `bga correlate CANDIDATE` where Plane 2 is beside it, else `bga blast` on the largest grower.
Different work: a pair that `compare` accepts, as `compute_next_steps`' `compare-with-a-run-that-pairs` names it.
No change beyond noise: `bga baseline` to widen the band. Improved: none.

## Decision

Files: bga/next_steps.py (`compare_steps`), bga/cli.py (`_execute_compare_and_write`), tests/unit/test_every_printed_next_step_runs.py
Guard: `tests/unit/test_every_printed_next_step_runs.py`
Mutation: map the regressed verdict to the baseline step -> the regressed case reds
Model: sonnet, high

## Out of Scope

The CI comment format and exit codes.

## Acceptance Test

One case per verdict in the UX-2900 guard; each step parses and runs on the fixture pair.
