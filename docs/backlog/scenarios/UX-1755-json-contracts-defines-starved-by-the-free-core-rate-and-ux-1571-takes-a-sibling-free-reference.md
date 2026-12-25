# UX-1755: `json-contracts.md` defines `starved` by the free-core rate, and `UX-1571` takes the reference where no sibling element ran and publishes `starved.reference`

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** architecture review 46, 2026-12-05 | **Serves:** a reader of `plane2.json`'s per-element `starved` block | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_contract_defines_starved_as_it_is_measured.py`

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

## Decision

The definition leaves the table cell for a short section of its own, *Time starved of cores*; the cell links it.

## Required Fix

The `starved` clause rewritten for the sibling-free reference, with a report from before `UX-1571` carrying
`reference: null` and the old rate; `reference`, `serial_wall_under_jobs_one_s` and `compile_cost_by_subtree` named beside it.

## Out of Scope

The viewer's wording of the finding (`correlate.py:1019`).

## Acceptance Test

A guard reads `STARVED_REFERENCE_KIND` and requires the clause to name it and `reference`; reverting the clause reddens it.

## Outcome

**The gap and the close**

```text
$ grep -c "sibling_free" docs/guides/json-contracts.md      main 0    now 2
$ python3 -m pytest -q tests/unit/test_the_contract_defines_starved_as_it_is_measured.py
4 passed
```

The old clause was wrong on a second point: a slow window counts only when other work used the cores. The guard runs that rule on
the same slow 20 s: alone (0 s starved), beside other work on 4 cores (20 s, 10 s lost), and the same on 64 cores.

**Mutations**

| mutation | red |
|---|---|
| `STARVED_REFERENCE_KIND` renamed; the clause's `sibling_free` sentence reverted | 1 failed each |
| the quantile 0.75 to 0.9; 30 s to 35 s | 1 failed each |
| any slow window counted; a host with idle cores exempt | 1 failed each |
| `compile_cost_by_subtree` unnamed | 1 failed |

The reverted sentence passed at first: `sibling_free` stood in a second sentence. The guard now reads the sentence.

**Verifier: HOLD, answered.** The first text exempted an element that left cores idle, and the code does not. It also named the siblings as having had the cores, where the code
compares times only. The section moved below the two paragraphs it had cut off.

**Deviation from the Required Fix:** the measuring code is in `tools/bst_native_build_tracer.py` and not `bga/plane2.py`, as the row had it.
