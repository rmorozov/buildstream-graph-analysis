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

Corrected 2026-12-24 (independent check): "without Plane 2 the step stays" holds only where the report's `Builders:`
line does not say less. No exceptions, a host-core cap included.

## Outcome

Fixture: the walk's runs in a store; a 1,202-element run for the timing.

**The gap measured** (`093057Z`, before): the report says 4 and `sweep` ends with

```text
    bga snapshot --fresh-cache -- bst --builders 5 build all.bst
```

The first close (commit `19d8c651c`) still proposed 5 under a host-core cap, a withheld recommendation and no
Plane 2; it ran a full `analyze`, so `sweep --max-capacity 20` went from 0.67 s to 4.64 s on 1,202 elements, and
a malformed sibling `plane2.json` crashed it.

**The close measured:**

```text
Knee point (PROCESS): capacity 5 (diminishing returns beyond this)
  No build at 5 builders is proposed. Keep 4 builders: each building element drew 0.87 cores, so the host's 4
  cores feed 4; the graph allows 5, the memory allows 9.
```

The cap is the count on the `Builders:` line (`none proposed` and `No builders count proposed` are 0); the reason
is the capacity verdict where it holds that count, else the line itself. 45 cells (3 walk runs x builders
1,2,4,8,16 x CPU 0.3,1.0,2.5): 0 propose more than the line.

Only the line's own inputs are computed (critical path, cache counts, Plane 2 attach, its two capacity sweeps):

| `sweep --max-capacity 20`, 1,202 elements | base | after |
|---|---|---|
| no `--plane2` | 0.48-0.59 s | 1.09-1.17 s |
| `--plane2` | 0.76-0.79 s | 1.29-1.64 s |

A sibling report the line cannot use is warned about once and the line is computed without it.

**Mutations** (guard: 8 tests):

| mutation | red |
|---|---|
| no count stops a build (`builders_kept`) | 6 failed, 2 passed |
| `sweep` ignores `--plane2` | 1 failed, 7 passed |
| a refused line not read | 1 failed, 7 passed |
| no retry without Plane 2 | 1 failed, 7 passed |
| the warning dropped | 1 failed, 7 passed |

**Against the Required Fix:** the text format alone computes the line, as it alone prints steps.
