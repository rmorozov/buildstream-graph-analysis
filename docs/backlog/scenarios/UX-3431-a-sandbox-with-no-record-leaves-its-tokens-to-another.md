# UX-3431: a sandbox that left no trace record leaves its tokens to another element

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-3088`'s breaker, round 299, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`_credit_held` credits a name's tokens to its one invocation's element, and counts invocations by the trace. Two sandboxes under one build root, pids 7
and 8, whose second left no START or END, as a sandbox of static tools does with the spine off; its five acquires split 2 and 3:

```text
jobserver_tokens_by_element   {"a.bst": tokens_held_max 2}
jobserver_tokens_unmapped     0
jobserver_tokens_withheld     0
```

b.bst's three acquires stand under a.bst. `UX-3088` closed it for a reused pid, where the shim's rows say how many sandboxes there were.

## Decomposition

surfaces: `_credit_held` and `_rows_by_sandbox` in `tools/jobserver/ledger.py`; what `JobserverReads.held` hands them
inputs: two sandboxes of one name, both traced, one traced, none traced; a build root per element
journey: read which element held the pool
gap: the count of a name's sandboxes comes from the records, and one may have left none
track: judgement

## Required Fix

A name is credited only when each decision row whose sandbox carries that name left a trace record. Otherwise its acquires are unmapped and the name is withheld.

## Out of Scope

Splitting one name's tokens between its sandboxes.

## Acceptance Test

The capture above credits no element and counts five unmapped acquires; with both sandboxes traced under their own names each is credited. Counting only traced
sandboxes reddens it.
