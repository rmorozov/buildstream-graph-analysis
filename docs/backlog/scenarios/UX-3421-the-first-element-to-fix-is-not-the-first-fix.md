# UX-3421: `the first element to fix` stands under a larger fix

**Priority:** Low | **Status:** 🔴 Not Started | **Found by:** the repeat outsider walk, 2026-12-24, main 5baf534a9, examples/06 renamed (/mnt/project-files/agent-skills-walk-2026-12-24-repeat/) | **Serves:** R1 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_first_fix_is_named_once.py`

## Motivation

`Next:` step 1 prices never-read edges at 20.4 s. Step 2 says `engine.bst is the first element to fix, worth 9.0 s`. The walker stopped to decide which
came first (`log.md`, S1).

## Decomposition

surfaces: the step that names the first element, `bga/next_steps.py` and `bga/findings.py`
inputs: an edges step above it, larger and smaller; none
journey: R1 chooses the first change
gap: two firsts

## Required Fix

Where an edge step above is worth more, the element step says it comes after it, and that its own figure is for the graph as it was.

## Decision

Files: bga/findings.py, bga/next_steps.py, tests/unit/test_the_first_fix_is_named_once.py
Guard: `tests/unit/test_the_first_fix_is_named_once.py`
Mutation: the order clause dropped
Model: sonnet, high

- **Route:** `After those edges, engine.bst is the first element to fix: worth 9.0 s on the graph as built`. With no larger edge step the sentence is unchanged.

## Out of Scope

Pricing the element on the changed graph.

## Acceptance Test

On the walk's first run the element step names its place after the edges; on a run with no edge step the text is unchanged.

## Outcome

Fixture: the walk's run `20261224T092707Z`, the `Next:` block of `bga analyze --plane2` and `bga correlate`.

**The gap measured** (before):

```text
18 never-read build edges ... are worth 20.4 s: as runtime edges, 33.4 s becomes 13.0 s.
engine.bst is the first element to fix, worth 9.0 s: the longest thing on the critical path at 13.0 s, 39.0% of it.

correlate:  engine.bst heads the ranked rows: what fixing it would save.
```

**The close measured** (after):

```text
18 never-read build edges ... are worth 20.4 s: as runtime edges, 33.4 s becomes 13.0 s.
After those edges, engine.bst is the first element to fix: worth 9.0 s on the graph as built — the longest thing
on the critical path at 13.0 s, 39.0% of it.

correlate:  After those edges, engine.bst heads the ranked rows: what fixing it would save on the graph as built.
```

Runs `092944Z` and `093057Z` have no edges step and their sentences are unchanged.

The joint-saving finding's step follows the same order:

```text
-> After those edges, start with core.bst, then the rest.
```

**Mutations** (guard: 7 tests):

| mutation | red |
|---|---|
| order clause dropped in `findings.compute_next_steps` | 1 failed, 3 passed |
| order clause dropped in `next_steps.correlate_steps` | 1 failed, 3 passed |
| the joint step left at `Start with` | 1 failed, 6 passed |
| `After those edges` for one edge in `correlate_steps` | 1 failed, 6 passed |

`test_analyze_leads_with_the_larger_restructuring.py` follows the new wording of the second step. One edge reads
`After that edge`.
