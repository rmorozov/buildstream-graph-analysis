# UX-3431: a sandbox that left no trace record leaves its tokens to another element

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-3088`'s breaker, round 299, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_element_left_out_for_a_shared_pid_is_listed.py`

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

## Decision

`Route:` the shims' decision rows count a name's sandboxes: each carries the `dir_tag` its records would take. A name is credited only when one row at most
carries it, and to that row's element. A name whose one sandbox left no record is withheld, as the row asks.
`Files:` `tools/jobserver/ledger.py`
`Guard:` `tests/unit/test_an_element_left_out_for_a_shared_pid_is_listed.py`
`Mutation:` count traced sandboxes alone; credit an untraced name to itself
`Class:` product
`Invariant:` no acquire is credited to an element unless its name was one sandbox's; every other acquire is in `jobserver_tokens_unmapped`
`Proof:` two sandboxes under one root, both, one or none traced: 0 credited, all acquires unmapped

## Attacks

- High: with no `bst show` a decision row has no `dir_tag`. Taken: its `element` is then the shim's spelling, and is counted.
- Low: a decision row lost to a full disk leaves one row for two sandboxes. Not taken: `UX-3580` covers a sandbox with one of its records missing.
- Low: a name with no decision row and no trace record is credited to itself, as before: a ledger alone has
  nothing else to go by.

## Required Fix

A name is credited only when each decision row whose sandbox carries that name left a trace record. Otherwise its acquires are unmapped and the name is withheld.

## Out of Scope

Splitting one name's tokens between its sandboxes.

## Acceptance Test

The capture above credits no element and counts five unmapped acquires; with both sandboxes traced under their own names each is credited. Counting only traced
sandboxes reddens it.

## Outcome

Closed in round 310, 2026-12-25. Two sandboxes under one root with a pid each, five acquires, main then this row:

```text
one traced    2 credited to the traced one, 0 unmapped, 3 lost   -> 0 credited, 5 unmapped
both traced   0 credited, 5 unmapped                             -> the same
```

4 mutations, each red: traced sandboxes counted alone; an untraced name credited to itself; no fallback to the shim's spelling; any tagged name withheld.

Deviation: none.
