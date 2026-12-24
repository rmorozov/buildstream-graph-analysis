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

## Outcome

Fixture: the walk's runs `20261224T093057Z` and `T092944Z` in a store, `bga sweep <run>`; the report says
`Keep 4 builders: ... so the host's 4 cores feed 4`, knee 5.

**The gap measured** (`093057Z`, before):

```text
Knee point (PROCESS): capacity 5 (diminishing returns beyond this)
...
Next:
  The sweep's knee is where more builders stop paying. Capture a build at 5 to check it, with an empty cache ...
    bga snapshot --fresh-cache -- bst --builders 5 build all.bst
```

**The close measured** (after; no `Next:` block):

```text
Knee point (PROCESS): capacity 5 (diminishing returns beyond this)
  No build at 5 builders is proposed. Keep 4 builders: each building element drew 0.87 cores, so the host's 4
  cores feed 4; the graph allows 5, the memory allows 9.
```

`092707Z` (knee 2, report 2) is unchanged: it still proposes a build at 2. A run with no Plane 2 report keeps
the step.

`sweep` computes the recommendation as `analyze` does, from the attachable Plane 2 report, so it now runs the
analysis once more on a run that has one and a knee (text format only).

**Mutations** (guard: 4 tests):

| mutation | red |
|---|---|
| the step does not read the recommendation (`_agreed_builders`) | 1 failed, 3 passed |
| `sweep` does not compute it | 1 failed, 3 passed |
| the host-core exception dropped | 2 failed, 2 passed |

**Against the Required Fix, for the session to judge:** where `host_cores` binds, the step stays although the
`Builders:` line holds the host's count: the report's own step there is "measure above that cap with bga sweep".
Without Plane 2 the `Builders:` pool line can also sit under the knee; the Acceptance Test keeps that step.
