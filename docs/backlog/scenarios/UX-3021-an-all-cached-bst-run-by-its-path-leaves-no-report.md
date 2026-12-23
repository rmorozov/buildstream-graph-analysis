# UX-3021: an all-cached `bst` that a script runs by its path leaves no report

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 272's breaker, second sighting of its file and class (`UX-2414`), 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/bst_native_build_tracer.py` · unrun-mode

**Guard:** none yet - `tests/unit/test_a_capture_reports_its_own_build.py` holds the case where a sandbox ran

## Motivation

`bga capture run --wrapped-log log -- ./script.sh`, where the shim's log is refused at its first line and the script then runs
`../bin/bst build core.bst` by its path, everything cached: "bga saw no build start", exit 1, no report and no samples. Main wrote a report
of 0 processes. With no refusal both exit 2, "without running `bst build`". Round 260's line under the same path and class is another defect.

## Decomposition

surfaces: `run_traced_build`'s refused path in `tools/bst_native_build_tracer.py`
inputs: a refused shim log and a by-path `bst`, all cached; the same with a sandbox; a capture with no refusal
gap: a `bst` no shim saw is known by its sandboxes alone

## Required Fix

A script that ran to its end after a refused log keeps the samples and the diagnostics it has, and the words claim no more than bga saw.

## Out of Scope

A by-path `bst` whose sandbox left a trace, which is reported.

## Acceptance Test

A refused shim log and an all-cached by-path `bst`: the host samples are kept; a mutation that discards them reddens it (container).
