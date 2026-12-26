# UX-3860: four readers of the report still pay more than once for a line

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** rounds 274, 310 and 331, the breaker | **Serves:** R3, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `tracer` · slow

**Guard:** none — open; the budget test of `UX-3782` names the shape

## Motivation

`UX-3293` closed the two costs that grew with every process. Four smaller ones stay, each measured in a container on round 331's tree:

```text
a block of one path costs 7.0 us, a path of a long block 0.9 us     300,000 paths: 2.09 s against 0.27 s
each unresolved `.bst` tag copies the set of all elements           3,000 of each: 0.31 s; 12,000 of each: 6.55 s
one shared shim pid puts the opens reader back on its expression    30,000 processes: 0.72 s, base 0.60 s
each shard reads the whole jobserver ledger                         400,000 rows, 4 shards: 1.25 s of CPU a shard
```

## Decomposition

surfaces: `tools/bst_native_build_tracer.py` `OpensReader._header`, `_spelled_by`, `_boxes`, `escape_fold`
inputs: a log of one-path blocks; 12,000 unresolved tags; a capture with a shared shim pid; a ledger of 400,000 rows
track: judgement: each is its own reader, so the design says which are worth the code

## Required Fix

`_spelled_by` asks one index per report. For the other three, a cheaper reading or the reason that none is worth it.

## Out of Scope

The hook's log format.

## Acceptance Test

12,000 unresolved tags against 12,000 elements cost under 0.5 s, by a count of calls. Mutation: the index built per tag.
