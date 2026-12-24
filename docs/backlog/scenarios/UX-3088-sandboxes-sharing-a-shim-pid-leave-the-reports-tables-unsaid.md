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

## Decision

`Route:` after `UX-3200` two sandboxes with a clock are told apart, so their tokens are credited too: a decision row goes to the sandbox of its pid by
order, when a pid has as many rows as sandboxes. What is still one pid without a clock keeps no name, and then is said: its acquire rows count in
`jobserver_tokens_unmapped`, and declared against used lists each element that Plane 1 says was built and no sandbox was named for, with the shared
pid as the reason, when the capture had one.
`Files:` `tools/bst_native_build_tracer.py`, `tools/jobserver/ledger.py`, `docs/guides/jobserver.md`
`Guard:` `tests/unit/test_an_element_left_out_for_a_shared_pid_is_listed.py`
`Mutation:` drop the unmapped count; drop the uncovered entry; credit both rows to the last sandbox
`Class:` product
`Invariant:` every acquire is credited to one element or counted as unmapped; every element built is in declared against used or listed as uncovered; no token is credited to two elements
`Proof:` two elements on one pid, with and without the clock, under per-element build roots and a project-wide one

## Attacks

- High: `jobserver_tokens_unmapped` counts acquires, not elements, so "add up to the elements built" cannot hold there. Taken: the token table's invariant is
  over acquires, and `jobserver_tokens_withheld` goes on counting names.
- High: under a project-wide `build-root` every sandbox has one name, so all are withheld, even with clocks. Taken where the correlation names them.
- Medium: the ledger's rows have no monotonic clock. Not needed: a tool's pid is read out of the trace, which has the id.
- Medium: one lost and one forged decision row keep the counts equal. Rows that lie are out of scope; a lost one makes the counts differ.
- Medium: the Acceptance Test's two elements are credited when there is a clock. Both cases are guarded.

## Required Fix

An element left out for a shared pid is counted as unmapped in the token table and listed as uncovered in declared against used.

## Out of Scope

Telling the two sandboxes apart.

## Acceptance Test

Two elements on one shim pid: both are in the unmapped count and in the uncovered list. Dropping either reddens its half.
