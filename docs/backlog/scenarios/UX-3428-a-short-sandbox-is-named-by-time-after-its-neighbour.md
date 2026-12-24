# UX-3428: a short sandbox that ends before its START line is printed is named after a neighbour, by timing

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the breaker on UX-3426, 2026-12-24 | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

With no commands digest, `correlate_invocations` asks for `span.start <= finished`, with no allowance for `bst`'s one-second
tick. `long.bst` is logged 0.4 to 60.4, `short.bst` at 11.4, and the sandbox runs 10.2 to 10.5: it resolves to `long.bst`. In the
breaker's simulated schedules without digests, 361 of 2,329 names were wrong.

## Decomposition

surfaces: the timing branch of `correlate_invocations` in `tools/bst_native_build_tracer.py`
inputs: a sandbox shorter than the tick; no digest; a digest that no log records beside an unsettled holder
journey: an old capture, or one whose argv the shim could not digest
gap: the timing guards start each sandbox after its START line

## Required Fix

The timing branch allows for the late START line as the commands branch does, so that the case is ambiguous.

## Out of Scope

Sandboxes with a digest (UX-3426).

## Acceptance Test

The input above is ambiguous; removing the allowance reddens it.
