# UX-2902: `whatif` with a selection ends by asking what the fix rebuilds

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2900 | **Found by:** the agent-skills design review, 2026-12-23 (thread "Design agent skills for bga"; audit on `567443f65`) | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_every_printed_next_step_runs.py`

## Motivation

`bga whatif tests/fixtures/with_timeline/run --element core.bst` prints the projected saving and stops. The next
question, what changing it costs every build, is `blast`; after a change it is a new capture.

## Decomposition

surfaces: the `whatif` producer in `bga/next_steps.py`; its call site in `bga/cli.py`
inputs: the fixture runs named in UX-2900, in a store and outside one
journey: from the `whatif` answer to the next question
gap: the answer ends without a command

## Required Fix

After an answer (not a refusal), one step per selected element: `bga blast ELEMENT RUN`. Where the run is in a
store with recorded targets, the same `measure-again` step `analyze` prints. A refusal keeps round 264's
`_whatif_examples`.

## Decision

Files: bga/next_steps.py (`whatif_steps`), bga/cli.py (`cmd_whatif`), tests/unit/test_every_printed_next_step_runs.py
Guard: `tests/unit/test_every_printed_next_step_runs.py`
Mutation: emit the blast step on a refusal too -> the refusal case reds (its step would follow no answer)
Model: sonnet, high

## Out of Scope

Wording the projection.

## Acceptance Test

Cases in the UX-2900 guard for an element and an edge selection.

## Outcome (round 265, 2026-12-23) — 🟢 Done

**Premise:** held — a priced selection ended on the projection's convention.

### The gap, measured

`bga whatif tests/fixtures/with_timeline/run --element core.bst` at `448e7245a`, last line: `A structural projection
over this run's measured durations: ... a re-capture is still the ground truth.` — and nothing after it.

### After

```text
  A structural projection ... a re-capture is still the ground truth.

Next:
  What changing core.bst rebuilds.
    bga blast core.bst tests/fixtures/with_timeline/run
```

A dropped edge `PRED SUCC` is an edit to `SUCC`'s recipe, so its step is `blast SUCC`. In a store with targets,
`analyze`'s measure-again step follows. A refusal (unmeasured, unknown, no such edge) and the empty selection, which
keeps `_whatif_examples`, print no `Next:`.

### Mutations verified red and reverted (7)

| # | mutation | reddened |
|---|---|---|
| A1 | the steps are offered after a refusal too | 3 failed, 15 passed |
| A2 | an edge's step names its predecessor | 1 failed, 17 passed |
| A3 | no measure-again step in a store | 1 failed, 17 passed |
| A4 | a repeated element is asked about twice | 1 failed, 49 passed |
| A5 | no cap on the selection's steps | 1 failed, 49 passed |
| A6 | the `+N more selected` words dropped | 1 failed, 49 passed |
| A7 | measure-again with no recorded target | 1 failed, 49 passed |

### Codex pass 2 (PR 489)

Measure-again is the recorded `argv=`, not `bst build <targets>`; withheld where it cannot be read back or the run
used a snapshot flag no step repeats (UX-2900's T5, T6).

### Deviation from the Required Fix

"Per selected element" has no element for an edge-only selection; the step is the dropped edge's successor. At most 3 elements get a step of their own; the third's sentence counts the rest.
