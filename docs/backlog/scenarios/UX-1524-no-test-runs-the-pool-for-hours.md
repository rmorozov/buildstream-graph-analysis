# UX-1524: no test runs the pool for hours or past 200,000 ledger rows

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

The largest ledger read in a guard is 200,000 rows (182 MiB before streaming); the longest pool
run is a test's. A real night build runs hours and many elements.

## Decomposition

surfaces: a synthetic long-run driver; `tools/jobserver/ledger.py`
guards: rows parsed and peak RSS bounded, not wall
gap: none
track: bounded

## Required Fix

A synthetic run of a million ledger rows and 1,000 elements: audit rows parsed per tick and
peak RSS stay bounded, and the final row balances.

## Out of Scope

Real-host walls.

## Acceptance Test

Rows parsed per tick stay constant; peak RSS under a stated bound. Mutation: re-read the
ledger from offset 0 each tick (red).

## Decision

## Outcome
