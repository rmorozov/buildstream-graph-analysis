# UX-3088: sandboxes that share a shim pid leave two of the report's tables, unsaid

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 277's breaker, second sighting of its file and class (`UX-2414`), 2026-12-24 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/bst_native_build_tracer.py` · identity

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Captures of 60 elements in a pid namespace with `pid_max` near 520, so that pids come round again, BuildStream 2.8.2, on `02ddb4cde`:

```text
jobserver_tokens_by_element             48 of 60 named, 12 share a pid, jobserver_tokens_unmapped 0
declared against used, one build-root   51 of 60 named, 10 share a pid, none listed as uncovered
```

The report does count the ambiguous sandboxes and lowers `attributed_share`; these two tables name neither the elements nor the gap.

## Decomposition

surfaces: the token table and declared-against-used in `tools/bst_native_build_tracer.py`
input classes: no shared pid; two sandboxes on one pid; a project-wide `build-root`
guards: each table's named and unnamed elements add up to those built

## Required Fix

An element left out for a shared pid is counted as unmapped in the token table and listed as uncovered in declared against used.

## Out of Scope

Telling the two sandboxes apart.

## Acceptance Test

Two elements on one shim pid: both are in the unmapped count and in the uncovered list. Dropping either reddens its half.
