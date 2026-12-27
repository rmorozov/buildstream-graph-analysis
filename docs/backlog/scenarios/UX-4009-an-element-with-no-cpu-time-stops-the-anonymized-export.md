# UX-4009: an element whose CPU time was not measured stops the anonymized export

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 337, exporting a real capture of a three-element build | **Serves:** R1 | **Topic:** store | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_disclosure_policy_names_what_the_producer_writes.py`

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

## Outcome (round 341, 2026-12-27) — 🟢 Done

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_the_disclosure_policy_names_what_the_producer_writes.py
7 passed in 1.55s
$ # mutation: the line taken out
E     plane2.json: binary_cost.e1.bst.note: not named by the policy
1 failed, 6 passed in 1.29s
```

**The gap, measured.** With the line out the export stops on the sentence of the Motivation.

**The close, measured.** `binary_cost` as the producer writes it for an element with no measured CPU beside one with it goes through `bundle.export_anonymized`, and both are in the archive with
their `available`. The note is class `F`, as the report's other fixed notes: it does not travel. The other producers that write `available: false` in this report were read; their notes are named.

**Deviation:** the exported capture is a fixture that holds the producer's own block, not a build with BuildStream.
