# UX-2960: a script that ends before its `bst build &` is a finished capture

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 269, on `UX-2683`'s healthy cells, 2026-12-23, pre-existing | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py`

## Motivation

`bga capture run -- s.sh`, where `s.sh` runs `bst build all.bst &` and ends 4 s later: the capture exits 0 at once with a report of
what had run, and nothing says that the build goes on. On BuildStream 2.8.2 that build then ends 0, its later elements in no
report (`leftbg.py`).

## Decomposition

surfaces: `run_wrapper_command`, `_Recorder` in `tools/bst_run_wrapped.py`
inputs: a script that ends while its build loads, builds, or prints its summary
gap: `_Recorder` knows that the shim lives and its build is not over, and the capture does not say it

## Decision

```text
Route:     Nothing changes in the capture: it ends with its script, with the script's exit, and the build goes on. The guide says so
           and names `wait` as the way to a whole report. The owner's choice of 2026-12-24, over the two below.
Rejected:  Wait for the build and name its status: built, falsified and taken out again in round 285. It changes what an exit 0 costs.
           Exit non-zero at once: a script that leaves its build on purpose would turn red.
Files:     docs/guides/cli.md
Size:      4
Guard:     test_a_build_run_through_a_wrapper_script_is_captured.py
Mutation:  the capture waits until the recorder's byte says "over"
Class:     product (R1)
Invariant: A capture ends with its script.
```

## Required Fix

The capture waits for the build it records, or says that it left it running and exits non-zero.

## Out of Scope

A second `bst build` of the script, which is not recorded.

## Acceptance Test

A script that ends 1 s into a 4 s fake build in its background: the log has `Return code:`, or the exit is not 0 and stderr names the
build. A mutation that drops the check reddens it (container).

## Outcome (round 285, 2026-12-24) — 🟢 Done

**Premise:** held; the behaviour stays, by the owner's decision.

### The gap and the close, measured

Real BuildStream 2.8.2; `bst ... build all.bst &`, then `sleep 3; exit 0` (`ACT=none p.py TREE leftbg`):

```text
main   exit 0 at 2.9 s, 17 processes and 3 mounts of the build go on
here   the same; `docs/guides/cli.md` now says it
```

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| the capture waits until the byte says "over" | `test_a_build_the_script_left_running_is_not_taken_for_a_dead_shims` |

**Deviation:** the Required Fix is declined: the capture neither waits nor exits non-zero. The guide's sentence is what a user gets.
