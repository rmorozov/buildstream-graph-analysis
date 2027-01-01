# UX-4685: the page of a recipe lacks what its card says is wrong

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-4665 | **Found by:** walk seed 15, findings 3 and 6, 2027-01-01 | **Serves:** R2 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`slow.bst` compiles one file at a time and never reads a dependency it names. Its card in the report says both, and so does `bga correlate`. Its own page, which the card links to, says neither:

```text
card     runs at only 0.99 cores ... computes serially        Opened no file staged by ... gen.bst
page     Most of its CPU went to compiling: 98% ... Made faster, it saves up to 14.4 s
         offers: compile less, compile it through a compiler cache
```

The same page changes what it compares with: at rest "The whole build 25.0 s", the build's own time; once a slider moves "22.4 s -> 9.6 s ... saves 12.8 s", the replay's.

## Decomposition

surfaces: `bga/viewer/recipe.js`, `bga/recipes.py`
inputs: an element with a finding of its own, one without, a page served and one saved, a slider at rest and moved
track: judgement

## Required Fix

The page of a recipe opens with the findings that its card has, and its two totals are of one kind, or the page says why they differ.

## Out of Scope

New findings.

## Acceptance Test

On the two fixtures with Plane 2, each finding on an element's card is on its recipe's page. Mutation: the findings left out.
