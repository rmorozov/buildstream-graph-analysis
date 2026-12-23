# UX-2852: churn's "Edited often" names the element when the edits were in its include

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Over a year of freedesktop-sdk `bga churn` prints `bpf.bst` with 51 commits edited. Its own file was edited 3 times;
`elements/include/linux.yml`, which it includes, 49. A reader opens `bpf.bst` and finds nothing to split.

## Decomposition

surfaces: `bga/churn.py`'s top table and `churn/v1`
inputs: an element with its own edits, one whose include is edited, one include with many consumers
journey: where do rebuilds come from; beside `UX-1806`
gap: the row names the file that reacts, not the one that is edited

## Required Fix

The row says which include the commits edited when most were not in the element's own file.

## Out of Scope

Advice on splitting the include (`UX-1806`).

## Acceptance Test

In a repository with one include edited ten times the table names the include; dropping the cause reddens it.
