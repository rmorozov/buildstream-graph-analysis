# UX-2904: `sweep` and `floors` end in the builders value to try

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2900 | **Found by:** the agent-skills design review, 2026-12-23 (thread "Design agent skills for bga"; audit on `567443f65`) | **Serves:** R5 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`bga sweep` ends at "Knee point (PROCESS): capacity 2" and `bga floors` at its pool size. Neither says how to
act on the number or how to check it.

## Decomposition

surfaces: the `sweep and floors` producer in `bga/next_steps.py`; its call site in `bga/cli.py`
inputs: the fixture runs named in UX-2900, in a store and outside one
journey: from the `sweep and floors` answer to the next question
gap: the answer ends without a command

## Required Fix

Where the run is in a store with recorded targets, both end with `bga snapshot -- bst --builders N build TARGETS`
at the knee (sweep) or the proposed builders (floors), then `bga compare @prev @last`. Outside a store, the
reason names the number and the snapshot step is withheld, as `compute_next_steps` withholds it.

## Decision

Files: bga/next_steps.py (`sweep_steps`, `floors_steps`), bga/cli.py (`cmd_sweep`, `cmd_floors`), tests/unit/test_every_printed_next_step_runs.py
Guard: `tests/unit/test_every_printed_next_step_runs.py`
Mutation: print the snapshot step outside a store -> the out-of-store case reds
Model: sonnet, high

## Out of Scope

Changing the knee or the proposal (round 267).

## Acceptance Test

Cases in the UX-2900 guard for each command, in a store fixture and outside one.
