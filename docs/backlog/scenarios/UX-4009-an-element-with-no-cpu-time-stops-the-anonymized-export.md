# UX-4009: an element whose CPU time was not measured stops the anonymized export

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 337, exporting a real capture of a three-element build | **Serves:** R1 | **Topic:** store | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

```text
$ bga bundle --export @last --anonymize -o a.tgz        BuildStream 2.8.2, an element that runs `sleep 1`
Error: 1 value path the disclosure policy does not clear, so nothing was written:
  plane2.json: binary_cost.e1.bst.note: not named by the policy
```

`tools/bst_native_build_tracer.py` writes `{"available": false, "note": ...}` for an element none of whose processes had its CPU time measured, and `bga/disclosure.py` names every other member of
`binary_cost` and not this one. Nothing leaks: the export refuses. But no such capture can be shared.

## Decomposition

surfaces: `bga/disclosure.py`
inputs: an element with no measured CPU beside one with it
track: mechanical

## Required Fix

The policy names the member, by the class the report's other fixed notes have.

## Out of Scope

Why the CPU time was not measured (`UX-2371`).

## Acceptance Test

The producer's own document for such an element has no gap under the policy, and the capture above exports. Mutation: take the line out.
