# UX-1515: the controller's decisions are not summarized, so an oscillating pool reads as a working one

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** analysis | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

Row 18 of the jobserver scenario doc (2026-12-01), taken by no round. The controller logs each
add and withdraw with its reason, but nothing counts decisions by reason or flags a pool that
grows and shrinks on alternate ticks.

## Decomposition

surfaces: `tools/jobserver/ledger.py`'s decision reader; the report's `jobserver` block
guards: a scripted controller run that oscillates
gap: the oscillation rule - direction changes per minute, or a reversal within N ticks
track: bounded

## Required Fix

Publish decisions by reason and an oscillation count; name the rule in the report.

## Out of Scope

Changing the controller's policy.

## Acceptance Test

A scripted run alternating add and withdraw reports its reversals; a steady run reports 0.
Mutation: count same-direction steps (red).

## Decision

## Outcome
