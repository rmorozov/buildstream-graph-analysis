# UX-3923: the report does not say which makes lost the pool

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 330's advisor and Codex on PR 564 (`UX-3921`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_slots_an_element_held_are_named.py`

## Motivation

A gated make whose pool is gone runs one job. It says so on its own stderr, in the element's build log, and since `UX-3921` in a ledger row (`alone`). The report says nothing, so an element
that ran slow for it reads as any other slow element.

## Decomposition

surfaces: `tools/jobserver/slots.py` (`jobserver_slots`, `UX-3742`); the pool's table in `bga analyze` and on the page
inputs: no such make; one; many in one element
gap: the row is written and nothing prints it
track: judgement - a count beside `gate`, or a finding of its own

## Required Fix

The report names the elements whose makes ran on their own slot, with how many.

## Out of Scope

Feeding such a make.

## Acceptance Test

A ledger with two `alone` rows of one element names it once with 2; with none, nothing is said. Mutation: the rows unread (red).

## Outcome (round 334, 2026-12-27)

Closed with `UX-3742`: `jobserver_slots.by_element.lone_makes` counts the `alone` rows of each element, one make once, under the name its sandbox gives.

```text
  Lost the pool and ran one job at a time: w.bst (2 makes)
```

With none, nothing is said. Mutations: the rows unread (2 red); the report's line taken out (1 red).

**The acceptance run** is `UX-3742`'s (74 passed), then with the mutation: in `slots.py`, `of(who)["lone_makes"] += 1` is `of(who)`.

```text
$ python -m pytest -q -n0 --tb=line tests/unit/test_the_slots_an_element_held_are_named.py
2 failed, 51 passed in 74.60s
E   AssertionError: one make's two rows are one
FAILED ...::test_makes_that_lost_the_pool_are_counted_on_their_element
FAILED ...::test_the_report_says_what_no_element_accounts_for_and_who_lost_the_pool
```

**Deviation:** none.
