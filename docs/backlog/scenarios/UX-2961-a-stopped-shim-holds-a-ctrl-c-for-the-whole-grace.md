# UX-2961: a stopped shim holds a Ctrl-C for the whole grace

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 269's second breaker pass, 2026-12-23, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/bst_run_wrapped.py` · signal

**Guard:** none — open; `tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py` is where it goes

## Motivation

`bga capture run -- s.sh`, the shim that records its `bst` stopped by a SIGSTOP, one Ctrl-C: `bst` is told nothing, since its shim is
to pass the signal on, and is killed when the grace is over: 36.2 s at a grace of 6 s, 330 s by default. `UX-2801` answers it for a
stopped inner capture. With that capture in the script's background main told `bst` at once, and now it is told at the grace's end.

## Decomposition

surfaces: `_Stop.tell`, `_Stop.running` in `tools/bst_run_wrapped.py`; `answers` in `tools/process_tree.py`
inputs: the shim of a capture, of an inner one, and of the one around it, stopped before and during the stop
gap: `shims` in `tell` asks for a handler, not for a process that runs

## Required Fix

The `bst` of a stopped shim is told directly, and the stop does not wait for that shim.

## Out of Scope

A stopped `bst`.

## Acceptance Test

A stopped shim and one Ctrl-C: the fake `bst` ends as stopped within 10 s. A mutation that tells the shim alone reddens it (container).
