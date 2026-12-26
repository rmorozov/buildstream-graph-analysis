# UX-3923: the report does not say which makes lost the pool

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 330's advisor and Codex on PR 564 (`UX-3921`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

A gated make whose pool is gone runs one job. It says so on its own stderr, in the element's build log, and since `UX-3921` in a ledger row (`alone`). The report says nothing, so an element
that ran slow for it reads as any other slow element.

## Decomposition

surfaces: `Fold.notes` in `pool_escapes.py`; `jobserver_gate`; the finding's text
inputs: no such make; one; many in one element
gap: the row is written and nothing prints it
track: judgement - a count beside `gate`, or a finding of its own

## Required Fix

The report names the elements whose makes ran on their own slot, with how many.

## Out of Scope

Feeding such a make.

## Acceptance Test

A ledger with two `alone` rows of one element names it once with 2; with none, nothing is said. Mutation: the rows unread (red).
