# UX-2683: a `bst` shim killed outright leaves its build running after the capture

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 251's sixth breaker pass, 2026-12-23, pre-existing | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`bga capture run -- ./build.sh`: the shim that records the script's `bst build` is killed with SIGKILL (an OOM kill does
it). `bst` has a session of its own, so it goes on; a script that ignores the status exits 0, and the capture ends beside
a build still running. The log has no `Return code:`, so the run is unfinished (`UX-2682`), and nothing says why.

## Decomposition

surfaces: `run_wrapper_command`, `_record_build` in `tools/bst_run_wrapped.py`; `builds` in `tools/capture_owner.py`
inputs: the shim killed while `bst` prints, and while it is silent; a wrapper that goes on, and one that ends
gap: the parent reads the shims' records and stops what they name only when it is itself stopped
track: judgement

## Required Fix

A build whose shim is gone is stopped when the wrapper ends, and the capture says so and exits non-zero.

## Out of Scope

`bga` itself killed with SIGKILL.

## Acceptance Test

A silent fake `bst` under a wrapper that exits 0, its shim killed: no process of the build is left, and the exit is not 0.
A mutation that skips the sweep reddens it.
