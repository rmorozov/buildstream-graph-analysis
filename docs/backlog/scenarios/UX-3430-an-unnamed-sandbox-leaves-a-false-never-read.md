# UX-3430: a sandbox nothing names leaves its element's dependencies "never read"

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-3088`'s breaker, round 299, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`UX-3088` withholds declared against used from an element that may own a nameless sandbox of a reused shim pid. A nameless sandbox with a pid of
its own does the same harm. a.bst ran two sandboxes under a project-wide build root; the second, which alone read dep.bst, logged no commands and
two elements were building:

```text
invocation_correlation.ambiguous   ["8"]
by_element                         {"buildstream-build": 4, "a.bst": 3}
unused_candidates                  a.bst: 0 of 4 files staged by dep.bst were opened during a.bst's build
uncovered_elements                 []
```

## Decomposition

surfaces: `_doubt_the_opens` and its caller in `tools/bst_native_build_tracer.py`
inputs: a sandbox ambiguous, unmatched, or ruled out by the logs; one with commands and one without; no sandbox unnamed
journey: read "never read" on a project with one build root, and drop the edge
gap: the correlation counts what it could not name, and the verdict beside it does not ask
track: judgement

## Required Fix

An element that may own a sandbox no name was found for, whatever its pid, is listed as uncovered. Measure first how many elements that withholds on a real
project-wide capture: one nameless sandbox in a wide build may doubt every element building beside it.

## Out of Scope

Naming more sandboxes.

## Acceptance Test

The capture above lists a.bst as uncovered and proposes no dependency; with the second sandbox named it is judged. Asking only the reused pids reddens it.
