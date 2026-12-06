# UX-1951: a wrapper's zero-second --help probe now counts as a work process

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the round-210 fixture re-record (d523f2e75), 2026-12-06 | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

Once `UX-1860`/`UX-1861` closed every record, the `ld.lld` wrapper's `ld.lld --help` probe on `pin.trace` became a
closed 0 s record and `work_process_count` went 1 -> 2 (peak still 1). It was an open record that the count
ignored. A probe that does no work inflates the work count an element reports.

## Decomposition

surfaces: the work-process count in `tools/bst_native_build_tracer.py`; `tests/fixtures/dtlto_link/pin.trace`
guards: a wrapped link with its probe; a real 0 s tool that is work
track: judgement - what tells a probe from work (argv, span, the wrapper's own mark)

## Required Fix

A wrapper's capability probe is not counted as a work process, by a mark the wrapper writes rather than by its name.

## Out of Scope

Probes outside the bga wrappers.

## Acceptance Test

`pin.trace`: `work_process_count` 1, peak 1. Mutation: the mark ignored (2, red).
