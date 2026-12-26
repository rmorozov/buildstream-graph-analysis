# UX-3746: no answer says how build cost moved across releases

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the state overview of 2026-11-22; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** R7, R8 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

A manager asks whether builds became dearer since the last release, and in what. `bga cache-trend` reads the caches of the runs it is given and `bga snapshot --aggregate`
weighs what the store holds; neither compares one release with another or says which elements moved.

## Decomposition

surfaces: a design page first; then `bga/run_store.py`, the CLI, the page
inputs: a store with several releases; mixed build types, variants and host classes; a release with too few runs
track: judgement: one Decision before any code, after the role work of round 322

## Required Fix

A Decision: what marks a release in a store, which runs may be compared (the class is host class and build type), what is reported, and whether it extends `--aggregate` or is a command of its own.

## Out of Scope

The implementation, filed from the Decision. Comparing projects: a store holds one.

## Acceptance Test

The Decision answers those four with a sample output drawn from a synthetic store of three releases, and names the guard for the first slice.
