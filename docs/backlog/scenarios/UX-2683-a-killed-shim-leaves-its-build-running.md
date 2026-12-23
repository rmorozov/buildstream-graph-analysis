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

## Decision

```text
Route:     The shim that records the build names itself, `PID-START`, by renaming a file made before the script starts, and
           renames it again once its build is over. When the script ends, or a Ctrl-C comes, a name with nobody behind it
           is a build nobody watches: the capture says so, sends SIGTERM to everything that carries the mark this shim gave
           its `bst`, SIGKILL 2 s later, and exits 1 where the script exits 0.
Rejected:  SIGINT and the grace, as at a Ctrl-C: BuildStream 2.8.2 prints at a SIGINT, and with the reader of its output
           gone it hangs, still there after 12 s; SIGTERM ends it in 0.1 s. PR_SET_PDEATHSIG on `bst`: it reaches `bst`
           alone, and `buildbox-casd` outlives every one of its deaths. The records in `shims.txt` as the list to end:
           they name `bst`, not the sandboxes and the casd it leaves when it is dead too. Reading the log for `Return
           code:`: a build stopped with its own message, or whose log was refused, has none either.
Files:     tools/bst_run_wrapped.py tools/process_tree.py docs/guides/cli.md
Size:      55
Guard:     test_a_build_run_through_a_wrapper_script_is_captured.py
Mutation:  no look when the script ends; none before the stop of a Ctrl-C; the exit left at 0; `bst` alone ended
Class:     product (R1, R4)
Invariant: When a capture of a script ends, no process carries the mark of a recording shim that is gone.
Proof:     "is its shim gone": `(pid, start)` in the name, written by that shim alone; the kernel's row for it.
           "is the build over": the second rename, made by that shim after `run_wrapped`. "is this process of that build":
           the shim's directory and pid in the environment the kernel keeps from its exec, or a parent that has them.
```

## Required Fix

A build whose shim is gone is stopped when the wrapper ends, and the capture says so and exits non-zero.

## Out of Scope

`bga` itself killed with SIGKILL.

## Acceptance Test

A silent fake `bst` under a wrapper that exits 0, its shim killed: no process of the build is left, and the exit is not 0.
A mutation that skips the sweep reddens it.
