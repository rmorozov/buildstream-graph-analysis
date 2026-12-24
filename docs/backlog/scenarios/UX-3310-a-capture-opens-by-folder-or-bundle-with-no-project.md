# UX-3310: a capture opens by its folder or its bundle, with no project

**Priority:** High | **Status:** 🔴 Not Started | **Found by:** a field report to the owner, 2026-12-24, reproduced on main `68951f237` | **Serves:** R1, R2, R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_capture_opens_by_folder_or_bundle.py`

## Motivation

A reader who is handed a capture has a snapshot folder or a bundle file. With no project beside it, `analyze`,
`graph`, `floors`, `sweep`, `view`, `compare`, `cutoff` and `cache-trend` on the snapshot folder failed on a missing
`run_context.json`, `whatif` ended in a traceback, a bundle file was "Not a directory", and `bundle --load` refused.
`timeline` was the reverse: it took the snapshot folder and refused `run/`.

## Decomposition

surfaces: `bga/run_store.py` (the one resolver), `bga/bundle.py`, `tools/bga_timeline.py`, and what prints a run's path
inputs: an alias, a run folder, a snapshot folder, a bundle, a cut bundle, a gzipped log, a folder that is no capture
journey: R4 opens what a CI job kept, on a machine with no checkout
gap: the resolver knew aliases alone

## Required Fix

Every argument that takes a run takes any of the three forms, through `run_store.resolve*`. A bundle is unpacked in
a directory deleted at exit, so everything printed names the bundle and not the copy. A path that names no capture is
returned untouched. A folder that is no run gets a sentence, not a traceback.

## Out of Scope

`bundle --load` still needs a project: it writes to a store. `blast --no-cost` with no `bst`. A copy left by `kill -9` or SIGTERM.

## Acceptance Test

The guard runs each reading command on each form from a directory with no project: exit 0, and no unpacked path in
the output. Mutation: the resolver ignores a snapshot folder, or a printed path skips `as_typed`: it reddens.
