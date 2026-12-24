# UX-3088: sandboxes that share a shim pid leave two of the report's tables, unsaid

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 277's breaker, second sighting of its file and class (`UX-2414`), 2026-12-24 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/bst_native_build_tracer.py` · identity

**Guard:** `tests/unit/test_an_element_left_out_for_a_shared_pid_is_listed.py`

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
`jobserver_tokens_unmapped`, and declared against used lists each element that Plane 1 says was built and no sandbox was named for, or that may own a
nameless one, with the shared pid as the reason.
`Files:` `tools/bst_native_build_tracer.py`, `tools/jobserver/ledger.py`, `docs/guides/jobserver.md`
`Guard:` `tests/unit/test_an_element_left_out_for_a_shared_pid_is_listed.py`
`Mutation:` drop the unmapped count; drop the uncovered entry; credit both rows to the last sandbox
`Class:` product
`Invariant:` every acquire is credited to one element or counted as unmapped; every element built is in declared against used or listed as uncovered; no token is credited to two elements
`Proof:` two elements on one pid, with and without the clock, under per-element build roots and a project-wide one

## Attacks

- High: `jobserver_tokens_unmapped` counts acquires, not elements, so "add up to the elements built" cannot hold there. Taken: the token table's invariant is
  over acquires, and `jobserver_tokens_withheld` goes on counting names.
- High: under a project-wide `build-root` every sandbox has one name, so all are withheld, even with clocks. Not taken: none is credited, and their acquires count as unmapped.
- Medium: the ledger's rows have no monotonic clock. Not needed: a tool's pid is read out of the trace, which has the id.
- Medium: one lost and one forged decision row keep the counts equal. Rows that lie are out of scope; a lost one makes the counts differ.
- Medium: the Acceptance Test's two elements are credited when there is a clock. Both cases are guarded.

## Required Fix

An element left out for a shared pid is counted as unmapped in the token table and listed as uncovered in declared against used.

## Out of Scope

Telling the two sandboxes apart.

## Acceptance Test

Two elements on one shim pid: both are in the unmapped count and in the uncovered list. Dropping either reddens its half.

## Outcome (round 299, 2026-12-24) — 🟢 Done

**Premise:** held.

### The gap, measured

```text
three elements on one shim pid, on 5c050cb6e
jobserver_tokens_by_element    {}, withheld 3, unmapped 0 of 9 acquires
declared against used          a.bst, b.bst in neither list
```

### After

```text
with the shim's clock          each element credited with its own sandbox's tokens, unmapped 0
without it                     withheld 2, unmapped 5 of 5
declared against used          each element no sandbox was named for is uncovered, with the shared process id as the reason
an element that may own a
nameless sandbox               uncovered too: its opens may be the other's
the guard                      21 passed; on 5c050cb6e 7 of its first 10 failed
```

### Mutations verified red and reverted (24)

| # | mutation | failed |
|---|---|---|
| M1 | no unmapped count | 4 |
| M2 | releases counted too | 4 |
| M3 | no uncovered entry | 5 |
| M4 | both rows to the last sandbox | 2 |
| M5 | the rows swapped | 2 |
| M6 | rows and sandboxes not compared | 1 |
| M7 | a sandbox with no trace record ignored | 1 |
| M8 | named elements left out | 1 |
| M9 | listed with no shared pid | 1 |
| M10 | a clockless pid not counted as nameless | 1 |
| M11 | a told-apart one not counted as nameless | 4 |
| M12 | the count of sandboxes not handed on | 2 |
| M13 | no doubt of a named element | 2 |
| M14 | every element doubted | 2 |
| M15 | an unsettled sandbox doubts nobody | 1 |
| M16 | a clockless sandbox the tag named doubts others | 1 |
| M17 | one second allowed before a start, not 30 | 1 |
| M18 | two sandboxes under one tag's name | 1 |
| M19 | a digest's owner read from its span alone | 1 |
| M20 | an element whose log ran no commands listed | 1 |
| M21 | with no Plane 1 nobody doubted | 1 |
| M22 | a tag two elements share taken, with a clock | 1 |
| M23 | that tag taken without one | 1 |
| M24 | rows with no id one pid | 1 |

### Deviation from the Required Fix

With a clock the tokens are credited, so the Acceptance Test's two elements are guarded without one. Under a project-wide build root all sandboxes
carry one name, so none is credited, clock or not, as before; their acquires now count as unmapped.
A sandbox with a pid of its own is `UX-3430` and `UX-3431`.
