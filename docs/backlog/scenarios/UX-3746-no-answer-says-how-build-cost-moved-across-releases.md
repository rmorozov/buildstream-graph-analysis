# UX-3746: no answer says how build cost moved across releases

**Priority:** Medium | **Status:** 🟡 In Progress — the Decision is written, the mark in it waits for the owner | **Depends on:** — | **Found by:** the state overview of 2026-11-22; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** R7, R8 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

A manager asks whether builds became dearer since the last release, and in what. `bga cache-trend` reads the caches of the runs it is given and `bga snapshot --aggregate`
weighs what the store holds; neither compares one release with another or says which elements moved.

## Decision

[`release-cost.md`](../../design/release-cost.md) holds the argument, the sample answer and what was turned down.

```text
Mark:      a name the pipeline declares, BGA_RELEASE or --release, kept as `release` in run-context/v9 beside build_class and not in it. The owner's choice; dates, a git tag
           and a variant dimension are the others.
Compared:  one class (build type, variant) on one host; finished builds of one kind; the last 10 of each release, none under 3; undeclared runs counted and left out.
Reported:  per release the median and longest time and the sum of the elements' median times; per pair of neighbours the change against the earlier noise, and the elements new,
           gone or outside their own noise, which with the rest add up to the difference.
Command:   `bga release-trend [--type T] [--bundles DIR] [--format json]`, a contract of its own, not an extension of --aggregate.
First:     the mark alone, since a capture without it can never be read for this.
Guard:     tests/unit/test_a_capture_names_its_release.py - the flag and the variable reach run-context.json, an undeclared capture is byte-identical to today's, two runs that differ
           only in release are one class for `compare`, the band and the aggregate, and the name survives a bundle and is replaced in an anonymized one.
Mutation:  put the name in build_class (the band empties at a new release); drop it from the bundle's rewriting (it leaves under its own name).
```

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
