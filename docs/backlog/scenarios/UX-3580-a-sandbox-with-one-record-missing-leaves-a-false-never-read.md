# UX-3580: a sandbox with its row or its trace missing leaves a dependency "never read"

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-3430`'s breaker, round 310, 2026-12-25, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`UX-3430` withholds what an element that may own a nameless sandbox never read. It asks the invocation rows of sandboxes that nothing names, so two others
pass. One is named, and left no START, END or opened path, as a sandbox of static tools does with the spine off. The other left records and no row: its row
was lost to a full disk. a.bst ran two sandboxes and the second alone read dep.bst; in either case dep.bst is offered as never read. Read from the code.

## Decomposition

surfaces: `_nameless_sandboxes` and its caller in `tools/bst_native_build_tracer.py`; what `_credit_held` counts in `tools/jobserver/ledger.py`
inputs: a row with no record, named and nameless; records with no row; both present; an element whose one sandbox left no record
journey: read "never read" for an element that ran twice, and drop the edge
gap: a sandbox's row and its trace are not matched to each other
track: judgement

## Required Fix

A sandbox whose row or whose trace is missing raises the doubt a nameless one does: for its own element when it is named, else for each that may own it.
Measure first how many elements that withholds on a real capture.

## Out of Scope

Finding the lost record.

## Acceptance Test

Both captures above propose no dependency for a.bst, and with every record present a.bst is judged. Dropping either half reddens it.
