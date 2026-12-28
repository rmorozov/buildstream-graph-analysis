# UX-2903: `correlate` ends by pricing the element it names first

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2900 | **Found by:** the agent-skills design review, 2026-12-23 (thread "Design agent skills for bga"; audit on `567443f65`) | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_every_printed_next_step_runs.py`

## Motivation

`bga correlate tests/fixtures/macro_micro/run tests/fixtures/macro_micro/plane2.json` ends with a join note. It
names `lib-b.bst` running 1.86 of 4 cores but no command prices fixing it.

## Decomposition

surfaces: the `correlate` producer in `bga/next_steps.py`; its call site in `bga/cli.py`
inputs: the fixture runs named in UX-2900, in a store and outside one
journey: from the `correlate` answer to the next question
gap: the answer ends without a command

## Required Fix

`correlate` ends with `bga whatif RUN --element E` for the first element its findings name, and `bga blast E RUN`.

## Decision

Files: bga/next_steps.py (`correlate_steps`), bga/cli.py (`cmd_correlate`), bga/correlate.py (read only), tests/unit/test_every_printed_next_step_runs.py
Guard: `tests/unit/test_every_printed_next_step_runs.py`
Mutation: name the last finding's element instead of the first -> the macro_micro case reds
Model: sonnet, high

## Out of Scope

New correlate findings.

## Acceptance Test

A case in the UX-2900 guard on `macro_micro`; dropping the step reddens it.

## Outcome (round 265, 2026-12-23) — 🟢 Done

**Premise:** held — `correlate` ended on its join note.

### The gap, measured

`bga correlate tests/fixtures/macro_micro/run tests/fixtures/macro_micro/plane2.json` at `448e7245a` ended on the
`(Joined on element UID ...)` note and the closing `=====` rule, with no command.

### After

```text
Next:
  core.bst heads the ranked rows: what fixing it would save.
    bga whatif tests/fixtures/macro_micro/run --element core.bst
  What changing core.bst rebuilds.
    bga blast core.bst tests/fixtures/macro_micro/run
```

Each step naming a store alias says where to run it; the guard requires that and runs it there. The element is the
first of `actionable`, the list the text ranks. No step where the attribution is unreliable.

### Mutations verified red and reverted (5)

| # | mutation | reddened |
|---|---|---|
| A1 | the last ranked element instead of the first | 2 failed, 20 passed |
| A2 | the unreliable-attribution gate dropped | 1 failed, 21 passed |
| A3 | `cmd_correlate` prints no block | 2 failed, 20 passed |
| A4 | the `Run it in <project>.` sentence removed | 7 failed, 44 passed |
| A5 | the blast step alone leaves it out | 2 failed, 49 passed |

### Codex pass 2 (PR 489)

The price step is gated on the analyzed durations, not the raw trace (UX-2900's T2).

### Deviation from the Required Fix

The whatif step is withheld where the element has no measured duration.
