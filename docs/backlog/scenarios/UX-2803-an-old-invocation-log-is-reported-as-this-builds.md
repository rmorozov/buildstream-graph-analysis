# UX-2803: an old invocation log is reported as this build's

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 260's breaker, on the answer to Codex, 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none yet - `tests/unit/test_a_refused_samples_file_is_named.py` holds the same claim for the samples files

## Motivation

`bga capture run --invocation-log inv.jsonl` over an earlier file, and a build that runs no sandbox: the report reads the earlier rows.
Three old rows with `spine_traced: true` gave `spine_policy {'sandboxes': 3, 'spine_traced': 3, 'policy': 'on'}`, exit 0 and no
`lost_records`; with no old file it is `None`. Main does the same, and so does a Ctrl-C before the build. An unnamed invocation log
goes to a fresh scratch path and is not affected.

## Decomposition

surfaces: `_copy_invocation_log` and the report step in `tools/bst_native_build_tracer.py`
inputs: an old `--invocation-log`, an old `--argv-log`; a build with no sandbox, one all cached, one interrupted before it began
gap: the log is copied out only if the shim made one, and the report reads whatever stands at the path

## Required Fix

No row of an earlier build's invocation log is read as this one's: a capture whose shim wrote none leaves none at that path.
A missing file must not trip the note of `UX-2632` about cut sandboxes on an all-cached build.

## Out of Scope

The samples files (`UX-2633`) and the build log.

## Acceptance Test

A capture that runs no sandbox beside an old `--invocation-log`: `spine_policy` is what a first run gives; a mutation that keeps the old
file reddens it (container).
