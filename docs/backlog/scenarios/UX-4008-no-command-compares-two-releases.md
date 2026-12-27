# UX-4008: no command compares two releases

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-4000, UX-4007 | **Found by:** round 337, the second slice of [`UX-3746`](UX-3746-no-answer-says-how-build-cost-moved-across-releases.md) | **Serves:** R7, R8 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

A capture can name its release (`UX-4007`), and nothing reads the name. [`release-cost.md`](../../design/release-cost.md) holds the answer wanted, with a sample and a script that draws it from a synthetic store.

## Decomposition

surfaces: a `bga` command and its contract, `bga/run_store.py`, `bga/store_aggregate.py`, `docs/guides/cli.md`
inputs: a fix release built after the next major has begun; a release under three nights; marks that are no version; two hosts and classes; failed and undeclared builds; a store and a tree of bundles
track: judgement: a new command and a new contract

## Required Fix

`bga release-trend [--type T] [--bundles DIR] [--format json]`, as the design page's sections 3 to 5 have it.

## Out of Scope

Dates for captures without a mark; the page's drawing; a gate.

## Acceptance Test

The design's synthetic store gives its sample: the planted changes named and nothing else, the rows and the rest adding up to the difference. Mutations: order by first capture; take a release of two nights as a base.
