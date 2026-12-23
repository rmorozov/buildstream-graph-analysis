# UX-2800: a Ctrl-C while a sleep lock is awaited is told as a partial build

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 260's breaker, second sighting of its file and class (`UX-2414`), 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/bst_native_build_tracer.py` · signal

**Guard:** `tests/unit/test_a_capture_reports_its_own_build.py`

## Motivation

`bga capture run --inhibit` with an inhibitor that does not answer, one SIGINT 1 s into the wait: "Interrupted (SIGINT). Analyzing what was
captured before the interrupt - this is a partial build", and a report of 0 processes is written. No `bst` was started. Round 241's line
under the same path and class is a different defect.

## Decomposition

surfaces: `run_traced_build`'s interrupted path in `tools/bst_native_build_tracer.py`
inputs: SIGINT in the lock wait, SIGINT as the pool opens, SIGINT during the build
gap: `Owner.began` knows that no build was started and the message does not ask it

## Decision

Designed with [UX-2803](UX-2803-an-old-invocation-log-is-reported-as-this-builds.md), whose Decision and Attacks cover this row.

## Required Fix

An interrupt before `bst` was started says that no build began, and writes no report.

## Out of Scope

The lock wait's length.

## Acceptance Test

A fake inhibitor that hangs and one SIGINT: the message names no partial build and no report is written; a mutation that ignores
`began` reddens it (container).
