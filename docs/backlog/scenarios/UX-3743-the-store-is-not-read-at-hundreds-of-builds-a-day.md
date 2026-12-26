# UX-3743: the snapshot store is not read at hundreds of builds a day

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the state overview of 2026-11-22; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** R4, R5 | **Topic:** store | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

The owner's load is several hundred review builds a day. `UX-0528` bounded the page's store section and `UX-1306` documented pruning, but no reading says what a
store or a bundle tree of that size weighs, what a comparison band costs to read from it, or how long a prune takes. The perf audit of 2026-09-28 also
lists two captures ending at once in one store as not measured: one may take the other's half-written snapshot as its baseline.

## Decomposition

surfaces: `bga/run_store.py`, `tools/bga_snapshot.py`, `gen-synthetic --store`
inputs: 300 and 3,000 snapshots, a store and a tree of bundles; two captures that end together
track: judgement: read first, file what the reading finds

## Required Fix

A pasted reading of size, `compare --band-from-class`, `snapshot --list` and `prune` at both sizes, and of two captures ending together. What is slow or wrong becomes rows.

## Out of Scope

Fixing what the reading finds: each finding is a row of its own.

## Acceptance Test

The table is in the Outcome with its commands and fixture; the pair is run with the first capture held between making its snapshot and finishing it.
