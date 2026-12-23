# UX-2801: an inner capture nobody waits for gets two seconds to stop

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 260's breaker, second sighting of its file and class (`UX-2414`), 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/bst_run_wrapped.py` · signal

**Guard:** none yet - `tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py` is where it goes

## Motivation

A script runs `timeout 600 bga capture run ... -- a.sh &` and `wait`; `a.sh` runs `bst` by its path, which needs 5 s to stop. One Ctrl-C ends
the script at once, so the outer capture's sweep sends SIGTERM and 2 s later SIGKILL, though it had said "waiting up to 300s". A `bst` found
through PATH is waited for. On main the same `bst` is left running. Round 241's line under the same path and class is a different defect.

## Decomposition

surfaces: `_Stop.ended` in `tools/bst_run_wrapped.py`
inputs: an inner capture in the background and in the foreground, its `bst` by path and through PATH
gap: `_Stop.running` holds the shims' records and not the captures that `ask` signalled

## Required Fix

The stop waits for each inner capture it has asked, under the same grace as a recorded build.

## Out of Scope

An inner capture killed by `kill -9` (`UX-2683`).

## Acceptance Test

The script above with a fake `bst` that takes 5 s to stop: it ends as stopped, with its summary; a mutation that does not wait for the
asked capture reddens it (container).
