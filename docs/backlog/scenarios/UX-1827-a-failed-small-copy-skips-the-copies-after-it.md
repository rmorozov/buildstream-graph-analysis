# UX-1827: a failed small copy in the capture's copy-out skips every copy after it

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1590` | **Found by:** round 202's UX-1590 verifiers (ENOSPC on the ledger and argv copies) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_failed_copy_ends_no_other_copy.py`

## Motivation

`copy_out` runs the small copies in sequence: an ENOSPC on the ledger copy skips the decisions copy, and one on
the argv copy leaves the ledger copy unlanded. The status files still land. Same order on 973fd4d6.

## Decomposition

surfaces: `copy_out` in `tools/bst_native_build_tracer.py`
guards: ENOSPC injected at each small copy
gap: one OSError ends the sequence
track: bounded

## Decision

In [`UX-2632`](UX-2632-a-torn-invocation-row-kills-the-whole-report.md): one Decision for round 251.

## Required Fix

Each small copy runs whatever an earlier one raised; the first error is reported after all ran.

## Out of Scope

The raw log's copy (`UX-157`).

## Acceptance Test

ENOSPC at each small copy in turn: every other copy lands. Mutation: stop at the first error (red).
