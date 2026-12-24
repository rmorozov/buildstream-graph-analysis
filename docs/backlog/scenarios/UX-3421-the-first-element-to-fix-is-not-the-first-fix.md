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
