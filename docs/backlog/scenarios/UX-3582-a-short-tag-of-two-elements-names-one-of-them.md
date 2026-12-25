# UX-3582: a short tag that two elements share is taken for the name of one

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-3430`'s breaker, round 310, 2026-12-25, pre-existing | **Serves:** R1, R2 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

With `build-root: /build/%{element-name}` the shim keeps the last segment alone, so `a.bst` and `sub/a.bst` are both tagged `a.bst`. The tag is a.bst's
whole name, so a sandbox of `sub/a.bst` that nothing resolves is counted under a.bst:

```text
sub/a.bst   offered dep.bst as never read, which that sandbox alone opened
a.bst       4 processes of sub/a.bst counted as its own
```

Medium: it needs a root of the project's own and two elements with one file name.

## Decomposition

surfaces: `sole` and `_nameless_sandboxes` in `tools/bst_native_build_tracer.py`; `element_from_build_root` in the shim
inputs: a default root, where the tag is the whole name; a root of its own, one file name or two; a tag the run does not list
journey: read declared against used in a project that sets its own build root
gap: a tag is matched to whole names only, whatever root it came from
track: judgement

## Required Fix

A tag from a root that need not hold the whole name is one element's alone only when no other listed name ends in it. The row's `project` tells the two
roots apart: it is set only for `/buildstream/<project>/`. The same check spares a listed `sub/b.bst` the doubt of an unlisted `b.bst` under default roots.

## Out of Scope

What the shim records as the element's name.

## Acceptance Test

The capture above names the sandbox after neither and withholds both. Counting whole spellings alone reddens it.
