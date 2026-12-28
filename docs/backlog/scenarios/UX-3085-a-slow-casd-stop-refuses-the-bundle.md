# UX-3085: a daemon slow to stop makes the export refuse the run

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1060 | **Found by:** CI on main, 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_every_exported_value_path_declares_what_it_discloses.py`

## Motivation

`bst-tests (ubuntu-24.04)` on d6e9d0588 (job 159036206938): `test_a_snapshot_of_a_real_build_exports_and_names_nothing[jobserver]` ended in

```text
bga.bundle.BundleError: 1 value path the disclosure policy does not clear, so nothing was written:
  run/run-context.json: pipeline_overhead[].phase: value 'Terminating buildbox-casd' is not on its allowlist
```

BuildStream 2.8.2 prints that phase only when `buildbox-casd` has not ended 0.5 s after its SIGTERM (`_cas/casdprocessmanager.py`), so
a loaded host's run cannot be exported at all, and the same build an hour later can.

## Decomposition

surfaces: the `phase` vocabulary in `bga/disclosure.py`
input classes: a phase BuildStream names by a constant; one that holds a path
guards: each constant exports; the one with a path is refused

## Required Fix

Put on the allowlist every phase 2.8.2 times outside an element under a constant name: `Checking sources`, `Loading artifacts`,
`Querying remotes for cached status` and `Terminating buildbox-casd`, beside the four there.

## Out of Scope

A fallback for a phase no list names: the export refusing it is `UX-1060`'s decision.

## Acceptance Test

A run context holding each phase, named by the converter that reads it from the log, exports; `Removing workspace directory <path>` does not.

## Outcome (session, 2026-12-23)

**Premise:** held. The four constants are read from the 2.8.2 sources: every `timed_activity` and `simple_task` with no element.

```text
$ pytest tests/unit/test_every_exported_value_path_declares_what_it_discloses.py
disclosure.py of d6e9d0588   4 failed, 127 passed
with the four                131 passed
```

### After

A run whose daemon was slow to stop exports, with the phase and its time in the bundle.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| M1 | the four constants removed | the four new cells |
| M2 | the vocabulary admits any text | the cell with a path |

### Deviation from the Required Fix

None. Not run here: a real build with a slow daemon; CI's `bst-tests` runs that cell, and the phase came in one job of many.
