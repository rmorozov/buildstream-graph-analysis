# UX-3427: in a build that was killed, a neighbour with the same commands takes the sandbox

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** the breaker on UX-3426, 2026-12-24 | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`build_spans_from_wrapped_log` drops an element with no end line, so `correlate_invocations` never sees it as a holder.
`a.bst` and `b.bst` both run `make -j1`; `a.bst` starts at 1.4 and never ends, `b.bst` is logged 2.4 to 5.4, and a's sandbox runs
0.95 to 4.45: it resolves to `b.bst`, where the rule says ambiguous. With an allowance of 1.0 s (before UX-3426) this input was
ambiguous, and one where b starts 0.9 s after the sandbox was wrong as well.

## Decomposition

surfaces: `build_spans_from_wrapped_log`, `correlate_invocations`, `_could_be` in `tools/bst_native_build_tracer.py`
inputs: `bst` killed; a nested step closed and the element not; every element ended
journey: a capture stopped by Ctrl-C or the OOM killer is reported all the same
gap: every guard's elements have an end line

## Required Fix

An element that started and never ended holds every sandbox after its start.

## Out of Scope

The allowances themselves (UX-3426).

## Acceptance Test

The input above is ambiguous; dropping the open element from the holders reddens it.
