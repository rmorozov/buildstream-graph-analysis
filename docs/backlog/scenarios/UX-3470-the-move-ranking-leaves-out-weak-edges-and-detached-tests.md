# UX-3470: the move ranking leaves out weak edges, detached tests and what each added element costs every bst call

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1809`, `UX-1810`, `UX-1811`, `UX-1816` | **Found by:** the session closing `UX-1815`, 2026-12-24; Medium from Low in round 333, since it carries its group's three Lows (`UX-3751`) | **Serves:** R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Lows:** `report` · message

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`bga moves` (`UX-1815`) ranks five kinds of change. Its `evidence` block names two more, `weak_edge` and `detach_tests`, as having no reading, and its
`[graph_size]` assumption says that what an added element costs every `bst` call is not priced. Each waits for a reading another row makes.

## Decomposition

Surfaces: `bga/moves.py`'s candidates and its `evidence` rows; `State` in `bga/move_replay.py`, which has no test-only edge. Input classes: a weak edge whose
artifact did break its consumer; an element with no test-only read; a tax larger than the gain; a reading not given. Journey: the graph owner's, from `bga churn` to the first move to try.

## Required Fix

Each kind gets its candidates from its row's reading, as the other five do: `weak_edge` from `UX-1816`, `detach_tests` from `UX-1809` and `UX-1810`. A move
that adds an element, a split or a detached test, is charged `UX-1811`'s tax. A kind whose reading the command was not given still says so.

## Out of Scope

The readings themselves.

## Acceptance Test

On a fixture where a detached test spares fewer builds than its element adds tax, the move is under the floor; a mutation dropping the tax puts it on the list.
