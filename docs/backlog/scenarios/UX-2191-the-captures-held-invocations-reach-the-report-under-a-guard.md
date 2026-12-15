# UX-2191: the capture's held invocations reach the report under a guard

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** UX-2187 verifier, mutation 23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write (`test_the_captures_held_invocations_reach_the_report.py`)

## Motivation

UX-2187's verifier set the `"held_invocations": held_invocations` literal in the capture's `main`
path (`bst_native_build_tracer.py`, the `report_block({...})` call) to `None`: all 47 of the row's
tests and 260 jobserver/ledger tests stayed green. Only a real capture reaches that literal, so a
later edit that drops it silently stops crediting held tokens and never reports a withheld one.

## Decomposition

Input classes: a capture with the mode on and one invocation per held name; the mode off (`None`).
Journey: `main` -> `JobserverReads.finish` -> `report_block`.

## Required Fix

The capture's report keys are assembled by a function a unit test can call with stub reads, and the
test asserts `held_invocations` reaches `report_block`.

## Out of Scope

How held tokens are credited (UX-2187).

## Acceptance Test

Mutation 23 (`"held_invocations": None`) reddens the guard (container).
