# UX-2901: `blast` ends by asking what the fix is worth

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2900 | **Found by:** the agent-skills design review, 2026-12-23 (thread "Design agent skills for bga"; audit on `567443f65`) | **Serves:** R2, R3 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`bga blast core.bst tests/fixtures/with_timeline/run` ends at "Work is the sum of those elements' own durations". The
reader knows what a change rebuilds but not what making the element faster would buy.

## Decomposition

surfaces: the `blast` producer in `bga/next_steps.py`; its call site in `bga/cli.py`
inputs: the fixture runs named in UX-2900, in a store and outside one
journey: from the `blast` answer to the next question
gap: the answer ends without a command

## Required Fix

On an element target with a run, `blast` ends with `bga whatif RUN --element TARGET` (what it is worth). Where the
project is a git checkout, a second step `bga churn` on that element says how often it changes. A path or
repository target names the elements it resolved to and offers the step for the first.

## Decision

Files: bga/next_steps.py (`blast_steps`), bga/cli.py (`_emit_blast`), tests/unit/test_every_printed_next_step_runs.py
Guard: `tests/unit/test_every_printed_next_step_runs.py`
Mutation: drop the whatif step from `blast_steps` -> the blast case reds
Model: sonnet, high

## Out of Scope

`--no-cost` with no snapshot (no run to price).

## Acceptance Test

A case per target kind in the UX-2900 guard; removing the step reddens its case.
