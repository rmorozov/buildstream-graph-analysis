# UX-3751: three lists of waiting findings have no one review

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the owner, on the same triage; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** whoever plans a round | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

A small finding waits in one of three places: `docs/backlog/bookkeeping.md` (a drift, `UX-998`), a `- low ·` line in a round document (a breaker's Low, `UX-2414`)
and `docs/backlog/parked.md` (an idea). Nothing lists them together. On `415f9cee5` the ledger's newest line is from round 174, 2026-10-12, and is still open; 182 Low
lines sit in 43 round documents, and no step reads one that has no second sighting.

A Low's key is `sha1("path · class")`: two faults of one class in one file count as one seen twice, and one fault classed two ways counts as two.

## Decomposition

surfaces: `tools/dev_bookkeeping.py`, `tools/dev_breaker_due.py` `low_sightings`, the retro skill, `docs/backlog/parked.md`
inputs: an open, a resolved and a promoted line of each kind; one key in two documents; two lanes that each add a line
track: judgement: where a Low's end is written, since its line stays in a closed round document

## Required Fix

One command lists what waits of all three kinds, oldest first, and the weekly retro reads it. A Low ends as a row, as fixed, or as dropped with a reason, never by age alone. A second sighting is judged on what breaks, not on the file and class only.

## Out of Scope

Moving the Low lines into one file: lanes would collide on it again (`UX-2413`). Giving a Low the ledger's three-sweep limit: `UX-2414` rejected it, as it drops a fault nobody saw twice.

## Acceptance Test

The command lists the open line of round 174 and the Lows with no end; a Low marked dropped leaves the list and its round document is unchanged; two different faults of one class in one file are not one sighting.
