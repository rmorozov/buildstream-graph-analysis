# UX-2902: `whatif` with a selection ends by asking what the fix rebuilds

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2900 | **Found by:** the agent-skills design review, 2026-12-23 (thread "Design agent skills for bga"; audit on `567443f65`) | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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
