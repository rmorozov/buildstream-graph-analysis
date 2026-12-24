# UX-3422: `whatif` leads with deleting edges that the advice moves to runtime

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the repeat outsider walk, 2026-12-24, main 5baf534a9, examples/06 renamed (/mnt/project-files/agent-skills-walk-2026-12-24-repeat/) | **Serves:** R1, R4 | **Topic:** cli | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_whatif_leads_with_the_runtime_figure.py`

## Motivation

`correlate` advises `as runtime edges, 33.4 s becomes 13.0 s` and prints the `whatif` command. That prints `33.4 s -> 2.4 s (-92.8%)` first, for a target that
lost 8 elements, and the 13.0 s two lines down as `If those 8 elements must still be built`. The advice needs a sentence telling the reader
which line to read (UX-3220).

## Decomposition

surfaces: the edge section of `render` in `bga/edge_whatif.py`; the pointer in `bga/next_steps.py`
inputs: a drop that prunes, one that does not, a dropped runtime edge, `--element` beside it
journey: R1 runs the printed command
gap: the headline answers a question the advice did not ask

## Required Fix

Where a drop prunes elements and the edges can move to runtime, the runtime figure is the headline and the deletion follows it.

## Decision

Files: bga/edge_whatif.py, bga/next_steps.py, docs/guides/cli.md, tests/unit/test_whatif_leads_with_the_runtime_figure.py
Guard: `tests/unit/test_whatif_leads_with_the_runtime_figure.py`
Mutation: the old order
Model: sonnet, high

- **Route:** text only. First `As runtime edges: 33.4 s -> 13.0 s (-61.1%); all 11 elements still built`, then `Deleted outright: 33.4 s -> 2.4 s, and 8 elements are no longer built`. No JSON key moves.
- The pointer in `next_steps.py` names the first line, or goes where it is no longer needed. The random-graph guard's regular expressions follow the new wording and lose no check.

## Out of Scope

The JSON document.

## Acceptance Test

On the walk's 18 edges the first figure is 13.0 s; a drop that prunes nothing prints as before; the random-graph guard passes over its 400 seeds.

## Outcome

Fixture: the walk's run `20261224T092707Z`, `bga whatif <run>` over the 18 edges `correlate` prints.

**The gap measured** (before):

```text
  Replayed makespan: 33.4 s -> 2.4 s (-93.0%); observed wall 35.6 s
  If those 8 elements must still be built (each edge moved to runtime-depends, not deleted): 13.0 s.

correlate:  Those 18 edges priced together: read the "must still be built" line, 13.0 s, the figure above.
```

**The close measured** (after):

```text
  As runtime edges: 33.4 s -> 13.0 s (-61.0%); all 11 elements still built; observed wall 35.6 s
  Deleted outright: 33.4 s -> 2.4 s, and 8 elements are no longer built

correlate:  Those 18 edges priced together.
```

A drop that prunes nothing, or drops a runtime edge, prints `Replayed makespan:` as before; `Work removed`,
the closure, the probe and `Together:` lines are unchanged. No JSON key moved. The pointer is gone.

**Mutations** (guard: 3 tests):

| mutation | red |
|---|---|
| the old order (the deletion as headline) | 1 failed, 2 passed |
| the pointer back on the `next_steps` step | 1 failed, 2 passed |
| random-graph guard: the runtime line prints the deletion's figure | 1 failed (`kept line`, `step`) |
| random-graph guard: the still-built count is the pruned closure | 1 failed (`kept line counts`) |

The random-graph guard passes its 400 seeds. Its regexes follow the two lines and it keeps each check, on the
runtime line's sign and `longer` too, plus both element counts. Four other tests follow the wording.

**Past the Decision's example:** `-61.0%`, not `-61.1%`, is what these durations give. `Together:` with
`--element` still states the deletion's figure and names what is not built.
