# UX-1755: `json-contracts.md` defines `starved` by the free-core rate, and `UX-1571` takes the reference where no sibling element ran and publishes `starved.reference`

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** architecture review 46, 2026-12-05 | **Serves:** a reader of `plane2.json`'s per-element `starved` block | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — open; `test_the_documents_keep_up_with_the_contracts.py` holds the keys, not the definition

## Motivation

`json-contracts.md:869`: "`starved` ... at a rate below the element's own free-core rate - the duration-weighted 75th
percentile of its windows with a core idle". `schemas.py:1490`: `uncontended_cores` is that percentile "over the sampled
time no other element was building in, whatever the host idle; over its windows with a host core free when `reference`
is null"; `plane2.py:5599` `STARVED_REFERENCE_KIND = "sibling_free"`.

```text
$ grep -c "sibling_free\|reference" docs/guides/json-contracts.md
0
```

The same section names neither `UX-1577`'s `serial_wall_under_jobs_one_s` nor `UX-1573`'s `compile_cost_by_subtree`.

## Decomposition

surfaces: `docs/guides/json-contracts.md:869` and the per-element table around it
guards: `tests/unit/test_the_documents_keep_up_with_the_contracts.py`
gap: the guard reads key names, not a definition
track: judgement

## Required Fix

The `starved` clause rewritten for the sibling-free reference, with a report from before `UX-1571` carrying
`reference: null` and the old rate; `reference`, `serial_wall_under_jobs_one_s` and `compile_cost_by_subtree` named beside it.

## Out of Scope

The viewer's wording of the finding (`correlate.py:1019`).

## Acceptance Test

A guard reads `STARVED_REFERENCE_KIND` and requires the clause to name it and `reference`; reverting the clause reddens it.
