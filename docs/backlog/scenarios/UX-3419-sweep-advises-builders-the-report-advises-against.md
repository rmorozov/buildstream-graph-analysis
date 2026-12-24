# UX-3419: `sweep` advises a builder count that the report advises against

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the repeat outsider walk, 2026-12-24, main 5baf534a9, examples/06 renamed (/mnt/project-files/agent-skills-walk-2026-12-24-repeat/) | **Serves:** R2 | **Topic:** cli | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_sweep_step_agrees_with_the_builders_line.py`

## Motivation

On one run the report says `Keep 4 builders: ... the host's 4 cores feed 4` and `do NOT raise capacity`, and `bga sweep` ends with
`Capture a build at 5 to check it` (`out/16`, `out/17` of the walk). `_agreed_builders` (`bga/next_steps.py`) checks the knee against memory only.

## Decomposition

surfaces: `_agreed_builders`, `sweep_steps` in `bga/next_steps.py`
inputs: a knee over the CPU limit, one under it, no Plane 2
journey: R2 sizes a host from both commands
gap: two commands give two counts for one run

## Required Fix

The sweep's step never proposes more builders than the report's own `Builders:` line for that run, and says why where the knee is higher.

## Decision

Files: bga/next_steps.py, bga/cli.py, tests/unit/test_a_sweep_step_agrees_with_the_builders_line.py
Guard: `tests/unit/test_a_sweep_step_agrees_with_the_builders_line.py`
Mutation: the CPU limit not read
Model: sonnet, high

- **Route:** `sweep_steps` takes the run's builder recommendation. Where that count is lower than the knee, no capture is proposed, and one line under the knee says what keeps the count: the cores.

## Out of Scope

The replay itself. The recommendation's rule.

## Acceptance Test

On a run whose cores feed 4 and whose knee is 5, `sweep` proposes no build at 5 and names the reason; without Plane 2 the step stays.
