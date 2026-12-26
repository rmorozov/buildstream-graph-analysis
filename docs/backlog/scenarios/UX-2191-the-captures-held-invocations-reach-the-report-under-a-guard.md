# UX-2191: the capture's held invocations reach the report under a guard

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** UX-2187 verifier, mutation 23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3763; the guard is that row's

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

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3763`](UX-3763-guards-of-the-pool-and-the-process-that-cannot-fail-on-what-they-name.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
