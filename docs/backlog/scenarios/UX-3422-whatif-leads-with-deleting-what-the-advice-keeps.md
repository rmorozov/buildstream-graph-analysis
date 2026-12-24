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
