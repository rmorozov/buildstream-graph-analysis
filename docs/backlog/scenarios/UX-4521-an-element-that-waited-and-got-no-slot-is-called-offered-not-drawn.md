# UX-4521: an element that waited minutes for a slot and got none is called "offered, not drawn"

**Priority:** Medium | **Status:** 🟡 In Progress | **Depends on:** — | **Found by:** reading `UX-4460`'s pool build again, 2026-12-30 | **Serves:** R4, R5 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`bga analyze` on the pool build of round 360 says "offered, not drawn" for 204 of its elements. That reads as: the pool had slots and the element did not want one. Many of them asked and waited:

```text
elements with a wait of over 10 s and no slot     138, and 74 of them read "offered, not drawn"
components/libvpx.bst                             waited 993 s, held 0
```

The wait stands in the same row (`wait_us`), and the verdict does not read it (`bga/correlate.py`, `jobserver_verdict`).

## Decomposition

surfaces: `bga/correlate.py` (`jobserver_verdict`), its readers `bga/report/text.py`, `bga/schemas.py`, the page, `docs/guides/json-contracts.md`
inputs: a wait with no slot; a short wait; a wait that was not read; a client that wrote no end
track: bounded: one more verdict

## Required Fix

An element whose clients waited for a slot and never held one gets a verdict of its own that says so.

## Out of Scope

Whether an element drew (`UX-4080`).

## Acceptance Test

On round 360's `above-libxml2-pool` no element with `wait_us` over 10 s reads "offered, not drawn". Mutation: the wait is not read (red).
